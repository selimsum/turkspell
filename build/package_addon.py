import os
import zipfile
import shutil
import json
import argparse

# Extensions and exact filenames that must be stored as UTF-8 text (read explicitly, not via OS raw copy)
TEXT_EXTENSIONS = {'.json', '.txt', '.md', '.css', '.html', '.js'}
TEXT_FILENAMES = {'LICENSE'}

# File patterns to exclude from packaging
EXCLUDED_FILENAMES = {'.DS_Store', 'Thumbs.db', 'ehthumbs.db'}


def package_profile(profile: str = "universal"):
    """Package a specific profile ('universal', 'tdk', 'thunderbird', 'thunderbird-tdk') into its corresponding .xpi file."""
    _root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    is_tdk = profile in ("tdk", "thunderbird-tdk")
    is_tb = profile in ("thunderbird", "thunderbird-tdk")

    if is_tdk:
        source_dir = os.path.join(_root_dir, "firefox-addon-tdk")
        xpi_name = "turkspell-thunderbird-tdk.xpi" if is_tb else "turkspell-tdk-addon.xpi"
        dic_src = os.path.join(_root_dir, "dist", "turkspell-tdk", "tr.dic")
        aff_src = os.path.join(_root_dir, "dist", "turkspell-tdk", "tr.aff")
    else:  # universal
        source_dir = os.path.join(_root_dir, "firefox-addon")
        xpi_name = "turkspell-thunderbird.xpi" if is_tb else "turkspell-addon.xpi"
        dic_src = os.path.join(_root_dir, "dist", "turkspell-universal", "tr.dic")
        aff_src = os.path.join(_root_dir, "dist", "turkspell-universal", "tr.aff")
        if not (os.path.exists(dic_src) and os.path.exists(aff_src)):
            dic_src = os.path.join(_root_dir, "tr.dic")
            aff_src = os.path.join(_root_dir, "tr.aff")

    # 1. Ensure dictionaries directory exists and copy appropriate dictionaries
    dict_dir = os.path.join(source_dir, "dictionaries")
    os.makedirs(dict_dir, exist_ok=True)
    if not os.path.exists(dic_src):
        raise FileNotFoundError(f"Source dictionary missing for {profile} profile: {dic_src}")
    if not os.path.exists(aff_src):
        raise FileNotFoundError(f"Source affix file missing for {profile} profile: {aff_src}")

    shutil.copy2(dic_src, os.path.join(dict_dir, "tr.dic"))
    shutil.copy2(aff_src, os.path.join(dict_dir, "tr.aff"))

    license_src = os.path.join(_root_dir, "LICENSE")
    if not os.path.exists(license_src):
        raise FileNotFoundError(f"Root LICENSE file missing: {license_src}")
    shutil.copy2(license_src, os.path.join(source_dir, "LICENSE"))

    # 2. Verify manifest.json is present
    manifest_path = os.path.join(source_dir, "manifest.json")
    if not os.path.exists(manifest_path):
        raise FileNotFoundError(
            f"manifest.json not found in {source_dir}. "
            "Make sure it exists before packaging."
        )

    with open(manifest_path, encoding="utf-8") as f:
        manifest = json.load(f)
    print(f"\n=== Packaging {profile.upper()} addon: {manifest.get('name', '(unnamed)')} v{manifest.get('version')} ===")
    print(f"Source: {source_dir}")
    print(f"Dictionaries: {dic_src}")

    # 3. Create zip (xpi) archive with deterministic ordering
    xpi_filename = os.path.join(_root_dir, xpi_name)
    if os.path.exists(xpi_filename):
        os.remove(xpi_filename)

    with zipfile.ZipFile(xpi_filename, "w", zipfile.ZIP_DEFLATED) as xpi:
        for root, dirs, files in os.walk(source_dir):
            dirs.sort()
            files.sort()
            for file in files:
                if file.startswith(".") or file.endswith(".pyc") or file in EXCLUDED_FILENAMES:
                    continue

                filepath = os.path.join(root, file)
                arcname = os.path.relpath(filepath, source_dir).replace(os.sep, "/")

                ext = os.path.splitext(file)[1].lower()
                if file in TEXT_FILENAMES or ext in TEXT_EXTENSIONS:
                    with open(filepath, "r", encoding="utf-8") as tf:
                        content = tf.read()
                    xpi.writestr(arcname, content.encode("utf-8"))
                else:
                    xpi.write(filepath, arcname)

                print(f"  + {arcname}")

    size_mb = os.path.getsize(xpi_filename) / (1024 * 1024)
    print(f"Successfully packaged: {xpi_filename} ({size_mb:.2f} MB)")
    return xpi_filename

def main():
    parser = argparse.ArgumentParser(description="Package Turkspell Firefox & Thunderbird Extension(s)")
    parser.add_argument(
        "--profile",
        choices=["universal", "tdk", "thunderbird", "thunderbird-tdk", "all"],
        default="all",
        help="Profile to package: 'universal', 'tdk', 'thunderbird', 'thunderbird-tdk', or 'all' (packages all variants)",
    )
    args = parser.parse_args()

    if args.profile == "all":
        package_profile("universal")
        package_profile("tdk")
        package_profile("thunderbird")
        package_profile("thunderbird-tdk")
    else:
        package_profile(args.profile)

if __name__ == "__main__":
    main()
