#!/bin/env python3
#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

import re

import common

BOOTLOADER = 'getprop("ro.boot.bootloader")'
MODEL = 'getprop("ro.boot.em.model")'
INDENT = '  '

MODEL_RE = re.compile(r'^require\s+model\s*=\s*(\S+)$')
FIRMWARE_RE = re.compile(r'^require\s+firmware(?:\.(.+?))?\s*=\s*(\S+)$')


def SplitAlternatives(value):
    alternatives = [v.strip() for v in value.split('|') if v.strip()]
    if not alternatives:
        raise ValueError(f'Empty alternatives: {value!r}')
    return alternatives


def BootloaderMismatch(firmwares):
    return ' && '.join(f'{BOOTLOADER} != "{fw}"' for fw in firmwares)


def ModelGuard(model):
    if len(model) == 7 and '-' not in model:
        return f'is_substring("{model}", {BOOTLOADER})'

    return f'{MODEL} == "{model}"'


def Emit(info, depth, line):
    info.script.AppendExtra(INDENT * depth + line)


def AppendGuarded(info, conds, body, depth=0):
    for offset, cond in enumerate(conds):
        Emit(info, depth + offset, f'if {cond} then')

    body(depth + len(conds))

    for offset in reversed(range(len(conds))):
        Emit(info, depth + offset, 'endif;')


def ParseAndroidInfo(android_info):
    if isinstance(android_info, bytes):
        android_info = android_info.decode('utf-8')

    required_models = []
    required_firmwares = []

    for line in android_info.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue

        match = MODEL_RE.match(line)
        if match:
            for model in SplitAlternatives(match.group(1)):
                if model not in required_models:
                    required_models.append(model)
            continue

        match = FIRMWARE_RE.match(line)
        if match:
            model = match.group(1)
            required_firmwares.append((model, SplitAlternatives(match.group(2))))
            if (
                model
                and not (len(model) == 7 and '-' not in model)
                and model not in required_models
            ):
                required_models.append(model)

    return required_models, required_firmwares


def AppendModelAssertion(info, models):
    cond = ' || '.join(f'{MODEL} == "{model}"' for model in models)
    info.script.AppendExtra(
        f'{cond} || abort("E3004: This package does not support your model; '
        f'you have \\"" + {MODEL} + "\\".");'
    )


def AppendFirmwareAssertion(info, model, firmwares, depth=0):
    latest = firmwares[-1]
    warn_msg = (
        f'ui_print("WARNING: You are not running {latest} firmware (have \\"" '
        f'+ {BOOTLOADER} + "\\"). Please update to avoid issues.");'
    )

    if model:
        Emit(info, depth, f'if {ModelGuard(model)} then')
        depth += 1

    conds = [BootloaderMismatch(firmwares[-1:])]
    AppendGuarded(info, conds, lambda depth: Emit(info, depth, warn_msg), depth)

    if model:
        Emit(info, depth - 1, 'endif;')


def AddImage(info, basename, dest):
    data = info.input_zip.read(f'IMAGES/{basename}')
    common.ZipWriteStr(info.output_zip, basename, data)
    image = dest.rsplit('/', 1)[-1]
    Emit(info, 0, f'ui_print("Patching {image} image unconditionally...");')
    Emit(info, 0, f'package_extract_file("{basename}", "{dest}");')


def AddModelImage(info, model, basename, dest):
    if f'RADIO/{basename}' not in info.input_zip.namelist():
        return

    data = info.input_zip.read(f'RADIO/{basename}')
    common.ZipWriteStr(info.output_zip, basename, data)
    image = dest.rsplit('/', 1)[-1]

    def body(depth):
        Emit(info, depth, f'ui_print("Patching {image} image for {model}...");')
        Emit(info, depth, f'package_extract_file("{basename}", "{dest}");')

    AppendGuarded(info, [ModelGuard(model)], body)


def OTA_Assertions(info, input_zip):
    android_info = input_zip.read('OTA/android-info-extra.txt')
    required_models, required_firmwares = ParseAndroidInfo(android_info)

    if required_models:
        AppendModelAssertion(info, required_models)

    if required_firmwares:
        Emit(info, 0, 'if getprop("ro.boot.custom_bootloader") != "1" then')
        for model, firmwares in required_firmwares:
            AppendFirmwareAssertion(info, model, firmwares, depth=1)
        Emit(info, 0, 'endif;')


def OTA_InstallEnd(info):
    AddImage(info, 'dtbo.img', '/dev/block/by-name/dtbo')
    AddImage(info, 'vbmeta.img', '/dev/block/by-name/vbmeta')
    AddImage(info, 'vendor_boot.img', '/dev/block/by-name/vendor_boot')
    AddModelImage(info, 'SC-53C', 'dtbo_jpn.img', '/dev/block/by-name/dtbo')


def FullOTA_Assertions(info):
    OTA_Assertions(info, info.input_zip)


def FullOTA_InstallEnd(info):
    OTA_InstallEnd(info)


def IncrementalOTA_Assertions(info):
    OTA_Assertions(info, info.target_zip)


def IncrementalOTA_InstallEnd(info):
    info.input_zip = info.target_zip
    OTA_InstallEnd(info)
