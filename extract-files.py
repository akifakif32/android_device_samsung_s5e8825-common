#!/usr/bin/env -S PYTHONPATH=../../../tools/extract-utils python3
#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

import tempfile

from extract_utils.fixups_blob import (
    BlobFixupCtx,
    File,
    blob_fixup,
    blob_fixups_user_type,
    run_cmd,
)
from extract_utils.fixups_lib import (
    lib_fixups,
    lib_fixups_user_type,
)
from extract_utils.main import (
    ExtractUtils,
    ExtractUtilsModule,
)
from extract_utils.tools import (
    DEFAULT_PATCHELF_VERSION,
    patchelf_version_path_map,
)

namespace_imports = [
    'device/samsung/s5e8825-common',
    'hardware/samsung',
    'hardware/samsung_slsi-linaro/exynos',
    'hardware/samsung_slsi-linaro/graphics',
    'hardware/samsung_slsi-linaro/interfaces',
]


def lib_fixup_vendor_suffix(lib: str, partition: str, *args, **kwargs):
    return f'{lib}_{partition}' if partition == 'vendor' else None


lib_fixups: lib_fixups_user_type = {
    **lib_fixups,
    'libuuid': lib_fixup_vendor_suffix,
}  # fmt: skip


def rename_dynamic_symbol(
    _ctx: BlobFixupCtx,
    _file: File,
    file_path: str,
    old_name: str,
    new_name: str,
    **_kwargs,
):
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8') as tmp:
        tmp.write(f'{old_name} {new_name}')
        tmp.flush()
        run_cmd(
            [
                patchelf_version_path_map[DEFAULT_PATCHELF_VERSION],
                '--rename-dynamic-symbols',
                tmp.name,
                file_path,
            ]
        )


blob_fixups: blob_fixups_user_type = {
    # Audio - Effects
    'vendor/lib64/soundfx/libswdap.so': blob_fixup()
        .sig_replace('08 09 40 f9 00 01 3f d6',
                     '20 00 80 52 1f 20 03 d5'),
    # DRM Widevine
    'vendor/lib64/libwvaidl.so': blob_fixup()
        .replace_needed('libprotobuf-cpp-lite-3.9.1.so', 'libprotobuf-cpp-full-3.9.1.so'),
    # GPS
    'vendor/bin/hw/gpsd': blob_fixup()
        # Skip the certificate fields that are only logged, newer BoringSSL moved them
        # Before: [ldr x8, [x20]]
        # After: [b 0x11fe78]
        .sig_replace('88 02 40 f9 76 03 40 f9 00 01 40 f9', '2b 00 00 14 76 03 40 f9 00 01 40 f9')
        # Store every WCDMA measured result in its own list node
        # Before: [ubfx w4, w8, #2, #1] [mov w0, #4] ... [bl 0xc0cc8]
        # After: [str x24, [x27]] [ldr x27, [x27, #8]] ... [nop]
        .sig_replace('04 09 02 53 80 00 80 52 01 02 80 52 e2 03 16 aa 63 f4 19 91 a4 cc fe 97',
                     '78 03 00 f9 7b 07 40 f9 01 02 80 52 e2 03 16 aa 63 f4 19 91 1f 20 03 d5')
        # Before: [str x24, [x27]]
        # After: [nop]
        .sig_replace('78 03 00 f9 9f 0b 00 f1', '1f 20 03 d5 9f 0b 00 f1'),
    # libssl
    'vendor/lib64/libssl-tm.so': blob_fixup()
        .replace_needed('libcrypto.so', 'libcrypto-tm.so'),
    # RIL
    'vendor/lib64/libVendorSemTelephonyProps.so': blob_fixup()
        .binary_regex_replace(rb'persist\.ril\.supportNrModefromCp', b'vendor.ril.supportNrModefromCp\x00'),
    'vendor/lib64/libsec-ril-impl.so': blob_fixup()
        # Always emit uiccApplicationsEnablementChanged
        # Before: [b.lt 0x00379464]
        # After: [nop]
        .sig_replace('1f 00 08 6b ab 01 00 54', '1f 00 08 6b 1f 20 03 d5')
        # Before: [b.lt 0x00382144]
        # After: [nop]
        .sig_replace('bf 02 08 6b ab 01 00 54', 'bf 02 08 6b 1f 20 03 d5'),
    # Security - Keymint
    (
        'vendor/lib64/libskeymint10device.so',
        'vendor/lib64/libskeymint_cli.so',
    ): blob_fixup()
        .add_needed('android.hardware.security.rkp-V1-ndk.so')
        .add_needed('libbase_shim.so')
        .call(rename_dynamic_symbol, 'OPENSSL_sk_new_null', 'sk_new_null')
        .call(rename_dynamic_symbol, 'OPENSSL_sk_num', 'sk_num')
        .call(rename_dynamic_symbol, 'OPENSSL_sk_push', 'sk_push')
        .call(rename_dynamic_symbol, 'OPENSSL_sk_value', 'sk_value')
        .replace_needed('android.hardware.security.keymint-V1-ndk_platform.so', 'android.hardware.security.keymint-V1-ndk.so')
        .replace_needed('android.hardware.security.secureclock-V1-ndk_platform.so', 'android.hardware.security.secureclock-V1-ndk.so')
        .replace_needed('android.hardware.security.sharedsecret-V1-ndk_platform.so', 'android.hardware.security.sharedsecret-V1-ndk.so')
        .replace_needed('libcrypto.so', 'libcrypto-v33.so'),
    # Sensors
    'vendor/lib64/libsensorlistener.so': blob_fixup()
        .add_needed('libshim_sensorndkbridge.so'),
    (
        'vendor/lib64/sensors.grip.so',
        'vendor/lib64/sensors.inputvirtual.so',
        'vendor/lib64/sensors.sensorhub.so',
    ): blob_fixup()
        .add_needed('libutils-v32.so')
        .binary_regex_replace(b'_ZN7android6Thread3runEPKcim', b'_ZN7utils326Thread3runEPKcim')
        .remove_needed('libhidltransport.so'),
    # Vaultkeeper
    'vendor/lib64/libvkmanager_vendor.so': blob_fixup()
        .binary_regex_replace(rb'ro\.factory\.factory_binary', b'ro.vendor.factory_binary\x00'),
}  # fmt: skip

module = ExtractUtilsModule(
    's5e8825-common',
    'samsung',
    namespace_imports=namespace_imports,
    blob_fixups=blob_fixups,
    lib_fixups=lib_fixups,
)

if __name__ == '__main__':
    utils = ExtractUtils.device(module)
    utils.run()
