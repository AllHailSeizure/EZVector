"""Refresh a plugin's Pixelorama catalog entry from its published GitHub releases."""

import base64
import json
import math
import os
import re
import subprocess
from urllib.parse import quote


CATALOG = "extension_repository.md"


def api(endpoint, *options, body=None):
    command = ["gh", "api", endpoint, *options]
    if body is not None:
        command.extend(["--method", "PUT", "--input", "-"])
    result = subprocess.run(
        command,
        input=json.dumps(body) if body is not None else None,
        text=True,
        stdout=subprocess.PIPE,
        check=True,
    )
    return json.loads(result.stdout)


def read_file(response):
    return base64.b64decode(response["content"]).decode("utf-8")


def latest_package(repo):
    pages = api(f"repos/{repo}/releases?per_page=100", "--paginate", "--slurp")
    packages = []
    for page in pages:
        for release in page:
            if release["draft"] or not release["published_at"]:
                continue
            assets = [
                asset for asset in release["assets"]
                if asset["state"] == "uploaded" and asset["name"].endswith(".pck")
            ]
            if assets:
                packages.append((release, assets))
    if not packages:
        raise SystemExit("No published PCK release is available.")
    release, assets = max(packages, key=lambda item: (item[0]["published_at"], item[0]["id"]))
    if len(assets) != 1:
        raise SystemExit(f"Expected one PCK in release {release['tag_name']}.")
    return release, assets[0]


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    refs = api(f"repos/{repo}/git/matching-refs/heads/catalog")
    if not any(ref["ref"] == "refs/heads/catalog" for ref in refs):
        print("This repository has no catalog branch.")
        return

    endpoint = f"repos/{repo}/contents/{CATALOG}"
    catalog = api(f"{endpoint}?ref=catalog")
    current = read_file(catalog)
    lines = current.splitlines()
    indexes = [index for index, line in enumerate(lines) if line.lstrip().startswith("[")]
    if not indexes:
        print("This catalog has no local plugin entry.")
        return
    if len(indexes) != 1:
        raise SystemExit("The catalog branch must contain one local plugin entry.")

    release, asset = latest_package(repo)
    tag = quote(release["tag_name"], safe="")
    name = asset["name"][:-4]
    manifest_path = quote(f"src/Extensions/{name}/extension.json", safe="/")
    manifest = json.loads(read_file(api(f"repos/{repo}/contents/{manifest_path}?ref={tag}")))
    version = float(manifest["version"])
    if manifest["name"] != name or not math.isfinite(version):
        raise SystemExit("The PCK name and catalog version must match the release manifest.")
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise SystemExit(f"GitHub did not provide a SHA-256 for {asset['name']}.")

    index = indexes[0]
    entry = {row[0]: row[1:] for row in json.loads(lines[index])}
    description = entry.get("description", [""])[0].removeprefix("Release candidate. ")
    if release["prerelease"]:
        description = "Release candidate. " + description
    entry.update(
        name=[name], version=[version], sha256=[digest[7:]], description=[description],
        download_link=[asset["browser_download_url"]],
    )
    lines[index] = json.dumps([[key, *values] for key, values in entry.items()])
    updated = "\n".join(lines) + "\n"
    if current == updated:
        print(f"The catalog already lists {release['tag_name']}.")
        return

    api(
        endpoint,
        body={
            "branch": "catalog",
            "sha": catalog["sha"],
            "message": f"List {name} {release['tag_name']} in Extension Explorer",
            "content": base64.b64encode(updated.encode("utf-8")).decode("ascii"),
        },
    )
    print(f"Updated the catalog for {name} {release['tag_name']}.")


if __name__ == "__main__":
    main()
