import os
import sys
import json
import time
import uuid
import base64
import hmac
import hashlib
import zipfile
import shutil
import argparse
import subprocess
import urllib.request
import urllib.parse
import urllib.error

def is_signed_xpi(xpi_path: str) -> bool:
    """Verify that an .xpi archive contains Mozilla cryptographic signatures."""
    if not os.path.exists(xpi_path):
        return False
    try:
        with zipfile.ZipFile(xpi_path, "r") as zf:
            names = set(zf.namelist())
            has_rsa = any(n.startswith("META-INF/") and n.endswith(".rsa") for n in names)
            has_sf = any(n.startswith("META-INF/") and n.endswith(".sf") for n in names)
            return has_rsa and has_sf
    except Exception:
        return False

def create_jwt(issuer: str, secret: str) -> str:
    """Generate a HS256 JWT for Mozilla AMO API authentication."""
    header = {"alg": "HS256", "typ": "JWT"}
    header_b64 = base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"=").decode()
    
    now = int(time.time())
    payload = {
        "iss": issuer,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + 300,  # 5 minutes validity
    }
    payload_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    
    signing_input = f"{header_b64}.{payload_b64}".encode()
    signature = base64.urlsafe_b64encode(
        hmac.new(secret.encode(), signing_input, hashlib.sha256).digest()
    ).rstrip(b"=").decode()
    
    return f"{header_b64}.{payload_b64}.{signature}"

def api_get(url: str, issuer: str, secret: str, max_retries: int = 3, timeout: int = 30):
    """Make an authenticated GET request to AMO API with retry on 5xx errors."""
    for attempt in range(1, max_retries + 1):
        token = create_jwt(issuer, secret)
        req = urllib.request.Request(url)
        req.add_header("Authorization", f"JWT {token}")
        req.add_header("User-Agent", "turkspell-release-automation")
        
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                return resp.status, json.loads(data.decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (500, 502, 503, 504) and attempt < max_retries:
                print(f"AMO API returned HTTP {e.code} on {url}. Retrying in 5s (attempt {attempt}/{max_retries})...")
                time.sleep(5)
                continue
            try:
                body = e.read().decode("utf-8")
                err_json = json.loads(body)
            except Exception:
                err_json = {"error": str(e)}
            return e.code, err_json
        except Exception as e:
            if attempt < max_retries:
                print(f"Network error calling AMO API: {e}. Retrying in 5s...")
                time.sleep(5)
                continue
            return 0, {"error": str(e)}
    return 0, {"error": "Max retries exceeded"}

def download_signed_file(file_url: str, output_path: str, issuer: str, secret: str) -> bool:
    """
    Download signed .xpi from AMO. Handles redirects to CDN/S3
    without forwarding the Authorization header to external hosts.
    """
    token = create_jwt(issuer, secret)
    
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(file_url)
    
    parsed_initial = urllib.parse.urlparse(file_url)
    if parsed_initial.hostname == "addons.mozilla.org":
        req.add_header("Authorization", f"JWT {token}")
    req.add_header("User-Agent", "turkspell-release-automation")

    try:
        with opener.open(req, timeout=60) as resp:
            content = resp.read()
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):
            target_url = urllib.parse.urljoin(file_url, e.headers.get("Location", ""))
            parsed_target = urllib.parse.urlparse(target_url)
            is_external = parsed_target.hostname != "addons.mozilla.org"
            
            download_req = urllib.request.Request(target_url)
            download_req.add_header("User-Agent", "turkspell-release-automation")
            if not is_external:
                download_req.add_header("Authorization", f"JWT {token}")
            with urllib.request.urlopen(download_req, timeout=120) as dl_resp:
                content = dl_resp.read()
        else:
            print(f"Failed to download from {file_url}: HTTP {e.code}")
            return False
    except Exception as e:
        print(f"Failed to download from {file_url}: {e}")
        return False

    temp_path = output_path + ".tmp"
    with open(temp_path, "wb") as f:
        f.write(content)

    # Validate that it is a valid zip/xpi
    try:
        with zipfile.ZipFile(temp_path, "r") as zf:
            bad_file = zf.testzip()
            if bad_file is not None:
                print(f"Corrupted zip in downloaded XPI at file: {bad_file}")
                os.remove(temp_path)
                return False
    except zipfile.BadZipFile:
        print("Downloaded file is not a valid zip archive.")
        os.remove(temp_path)
        return False

    if os.path.exists(output_path):
        os.remove(output_path)
    shutil.move(temp_path, output_path)
    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"Successfully downloaded signed .xpi to {output_path} ({size_mb:.2f} MB)")
    return True

def try_fetch_signed_xpi(addon_id: str, version: str, issuer: str, secret: str, output_path: str) -> bool:
    """Query AMO API for version details and download the file if available and approved."""
    encoded_id = urllib.parse.quote(addon_id)
    url = f"https://addons.mozilla.org/api/v5/addons/addon/{encoded_id}/versions/{version}/"
    status_code, data = api_get(url, issuer, secret)

    if status_code == 404:
        # Try prepending 'v' if plain version didn't match
        url_v = f"https://addons.mozilla.org/api/v5/addons/addon/{encoded_id}/versions/v{version}/"
        status_code, data = api_get(url_v, issuer, secret)

    if status_code != 200:
        return False

    # Extract file object
    file_obj = data.get("file")
    if not file_obj:
        files = data.get("files", [])
        if files and isinstance(files, list):
            file_obj = files[0]

    if not file_obj or not isinstance(file_obj, dict):
        print(f"Version {version} exists on AMO, but no file object was found in API response.")
        return False

    file_url = file_obj.get("url")
    file_status = file_obj.get("status", "")
    print(f"AMO API Version {version} file status: {file_status}")

    if file_status == "unreviewed":
        return False

    if not file_url:
        print(f"Version {version} found on AMO, but download URL is not yet populated.")
        return False

    return download_signed_file(file_url, output_path, issuer, secret)

def run_web_ext_lint(source_dir: str) -> subprocess.CompletedProcess:
    """Run `npx web-ext lint` to validate addon package locally before signing."""
    cmd = ["npx", "web-ext", "lint", "--source-dir", source_dir]
    print(f"Pre-validating extension with web-ext lint (--source-dir {source_dir})...")
    shell = os.name == "nt"
    return subprocess.run(cmd, capture_output=True, text=True, shell=shell)

def run_web_ext_sign(source_dir: str, issuer: str, secret: str, artifacts_dir: str, channel: str = "listed", metadata_file: str = None) -> subprocess.CompletedProcess:
    """
    Run `npx web-ext sign` with credentials passed via environment variables
    to prevent secrets leaking into process command line arguments.
    """
    env = os.environ.copy()
    env["WEB_EXT_API_KEY"] = issuer
    env["WEB_EXT_API_SECRET"] = secret

    cmd = [
        "npx", "web-ext", "sign",
        "--source-dir", source_dir,
        "--channel", channel,
        "--artifacts-dir", artifacts_dir,
        "--approval-timeout", "600000",
        "--timeout", "600000",
    ]
    if metadata_file and os.path.exists(metadata_file):
        cmd.extend(["--amo-metadata", metadata_file])
    print(f"Running: npx web-ext sign --source-dir {source_dir} --channel {channel} --approval-timeout 600000...")
    shell = os.name == "nt"
    return subprocess.run(cmd, capture_output=True, text=True, shell=shell, env=env)

def sign_addon_profile(source_dir: str, output_path: str, addon_id: str, version: str, channel: str, issuer: str, secret: str, root_dir: str, artifacts_dir: str, metadata_file: str = None) -> bool:
    print(f"\n========================================================")
    print(f"=== AMO Signing Pipeline for {addon_id} v{version} (channel: {channel}) ===")
    print(f"Source dir: {source_dir}")
    print(f"Output path: {output_path}")
    print(f"========================================================")

    # 1. Pre-check: Check if this version is ALREADY approved and signed on AMO
    print(f"Pre-checking if v{version} is already signed and available on AMO...")
    if try_fetch_signed_xpi(addon_id, version, issuer, secret, output_path):
        print(f"Success! Version {version} was already signed on AMO. Downloaded signed .xpi.")
        return True

    # 2. Pre-validate extension locally using web-ext lint
    lint_res = run_web_ext_lint(source_dir)
    if lint_res.returncode != 0:
        print("--- web-ext lint error ---", file=sys.stderr)
        if lint_res.stdout:
            print(lint_res.stdout, file=sys.stderr)
        if lint_res.stderr:
            print(lint_res.stderr, file=sys.stderr)
        print("Error: web-ext lint detected validation errors in the extension. Aborting before upload.", file=sys.stderr)
        return False
    else:
        print("Extension passed local web-ext lint validation.")

    # 3. Resolve AMO metadata (license & category requirements for listed releases)
    if not metadata_file:
        candidate_meta = os.path.normpath(os.path.join(root_dir, "amo-metadata.json"))
        if os.path.exists(candidate_meta):
            metadata_file = candidate_meta

    # Isolate profile artifacts directory to avoid collision across runs or profiles
    prof_subdir = addon_id.replace("@", "_").replace(".", "_")
    profile_artifacts_dir = os.path.join(artifacts_dir, prof_subdir)
    if os.path.exists(profile_artifacts_dir):
        shutil.rmtree(profile_artifacts_dir, ignore_errors=True)
    os.makedirs(profile_artifacts_dir, exist_ok=True)

    sign_res = run_web_ext_sign(source_dir, issuer, secret, profile_artifacts_dir, channel=channel, metadata_file=metadata_file)

    print("--- web-ext stdout ---")
    print(sign_res.stdout)
    if sign_res.stderr:
        print("--- web-ext stderr ---")
        print(sign_res.stderr)

    # Check if web-ext produced a signed .xpi directly in the isolated folder
    signed_candidates = []
    if os.path.exists(profile_artifacts_dir):
        for f in os.listdir(profile_artifacts_dir):
            if f.endswith(".xpi"):
                signed_candidates.append(os.path.join(profile_artifacts_dir, f))

    if sign_res.returncode == 0 and signed_candidates:
        latest_file = max(signed_candidates, key=os.path.getmtime)
        shutil.copyfile(latest_file, output_path)
        if is_signed_xpi(output_path):
            print(f"Successfully signed .xpi with web-ext (verified META-INF signatures): {output_path}")
            return True
        else:
            print(f"Warning: Produced .xpi at {output_path} does not appear to contain META-INF signatures.")

    # Fail fast if AMO rejected the upload due to validation or bad request submission failure
    combined_output = (sign_res.stdout or "") + "\n" + (sign_res.stderr or "")
    if any(keyword in combined_output for keyword in [
        "Validation failed",
        "WebExtError: Validation failed",
        "JSON_INVALID",
        "Submission failed (2): Bad Request",
        "This field, or custom_license, is required",
    ]):
        print(f"\nError: Extension submission/validation failed on AMO for {addon_id}. See validation error messages above.", file=sys.stderr)
        return False

    # 4. Resilience Fallback: Poll AMO API
    print(f"\nweb-ext sign exited with code {sign_res.returncode}.")
    print(f"Initiating resilient status polling via Mozilla AMO API directly for {addon_id}...")

    max_poll_seconds = 360  # 6 minutes
    poll_interval = 15
    start_time = time.time()
    attempt = 1

    while time.time() - start_time < max_poll_seconds:
        print(f"Polling AMO API for signed .xpi (Attempt {attempt}, elapsed {int(time.time() - start_time)}s)...")
        if try_fetch_signed_xpi(addon_id, version, issuer, secret, output_path):
            if is_signed_xpi(output_path):
                print(f"Resilient recovery succeeded! Downloaded verified signed .xpi for v{version}.")
                return True
            else:
                print(f"Downloaded file at {output_path} but missing META-INF signatures.")
        
        attempt += 1
        time.sleep(poll_interval)

    print(f"Error: Unable to obtain signed .xpi for {addon_id} v{version} after {max_poll_seconds} seconds.", file=sys.stderr)
    return False

def main():
    parser = argparse.ArgumentParser(description="Sign Firefox Add-on with Mozilla AMO and automatic retry resilience")
    parser.add_argument("--profile", choices=["universal", "tdk", "all"], default=None, help="Profile to sign: 'universal', 'tdk', or 'all'")
    parser.add_argument("--version", help="Extension version (default: from manifest.json)")
    parser.add_argument("--addon-id", help="Gecko Addon ID (default: from manifest.json)")
    parser.add_argument("--channel", default=os.getenv("AMO_CHANNEL", "listed"), choices=["listed", "unlisted"], help="Release channel on AMO (default: listed)")
    parser.add_argument("--source-dir", default=None, help="Source directory")
    parser.add_argument("--output", default=None, help="Output signed .xpi destination path")
    parser.add_argument("--artifacts-dir", default="./signed_dist", help="web-ext artifacts directory")
    parser.add_argument("--amo-metadata", help="Path to AMO metadata JSON file")
    parser.add_argument("--verify", help="Check whether a specific .xpi file is cryptographically signed and exit")
    args = parser.parse_args()

    if args.verify:
        if is_signed_xpi(args.verify):
            print(f"VERIFIED: {args.verify} is cryptographically signed (contains META-INF signatures).")
            sys.exit(0)
        else:
            print(f"FAILED: {args.verify} is NOT signed or missing META-INF signatures.")
            sys.exit(1)

    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    artifacts_dir = os.path.normpath(os.path.join(root_dir, args.artifacts_dir))

    # Read credentials
    issuer = os.getenv("AMO_KEY") or os.getenv("AMO_JWT_ISSUER")
    secret = os.getenv("AMO_SECRET") or os.getenv("AMO_JWT_SECRET")

    if not issuer or not secret:
        print("AMO credentials not configured (AMO_KEY/AMO_SECRET missing).")
        print("Proceeding with unsigned .xpi package(s).")
        sys.exit(0)

    # Determine targets to sign
    targets = []
    if args.profile == "all":
        targets = [
            ("universal", "./firefox-addon", "./turkspell-addon.xpi"),
            ("tdk", "./firefox-addon-tdk", "./turkspell-tdk-addon.xpi"),
        ]
    elif args.profile == "universal":
        targets = [("universal", "./firefox-addon", "./turkspell-addon.xpi")]
    elif args.profile == "tdk":
        targets = [("tdk", "./firefox-addon-tdk", "./turkspell-tdk-addon.xpi")]
    else:
        s_dir = args.source_dir or "./firefox-addon"
        o_path = args.output or "./turkspell-addon.xpi"
        targets = [("custom", s_dir, o_path)]

    overall_success = True
    for prof_name, s_dir, o_path in targets:
        full_source = os.path.normpath(os.path.join(root_dir, s_dir))
        full_output = os.path.normpath(os.path.join(root_dir, o_path))

        manifest_path = os.path.join(full_source, "manifest.json")
        if not os.path.exists(manifest_path):
            print(f"Error: manifest.json not found at {manifest_path}", file=sys.stderr)
            overall_success = False
            continue

        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)

        addon_id = (args.addon_id if len(targets) == 1 else None) or manifest.get("browser_specific_settings", {}).get("gecko", {}).get("id") or "turkspell@mozilla.org.tr"
        version = args.version or manifest.get("version", "0.1.0")

        success = sign_addon_profile(
            source_dir=full_source,
            output_path=full_output,
            addon_id=addon_id,
            version=version,
            channel=args.channel,
            issuer=issuer,
            secret=secret,
            root_dir=root_dir,
            artifacts_dir=artifacts_dir,
            metadata_file=args.amo_metadata
        )

        if not success:
            overall_success = False
            print(f"Warning: Signing failed for profile '{prof_name}' ({addon_id}).", file=sys.stderr)

    if not overall_success:
        sys.exit(1)

if __name__ == "__main__":
    main()
