# EZVector

Starter repository for a Pixelorama plugin. The plugin's behavior is to be decided.

GitHub Actions builds the ZIP and PCK and checks that the ZIP loads in Pixelorama 1.2.4. Once the plugin registers a tool, change the smoke-test option in the workflow from `--load-only` to `--require-tool` to check its registration.

## Releasing

In GitHub, open **Actions → Release → Run workflow**, choose the repository's default branch, and enter a version tag such as `v0.1`. The workflow requires passing CI for that commit, builds the ZIP and PCK, creates the tag, and publishes both packages with their SHA-256 checksums. Use the PCK and its checksum for the Pixelorama Extension Explorer catalog.
