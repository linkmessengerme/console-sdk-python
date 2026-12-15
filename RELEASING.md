# Releasing

Use `Link Messenger <dev@linkmessenger.me>` for Git authors, committers and
taggers. Publish through the Link Messenger account or GitHub Actions. Review
source, history and built archives for personal names, paths and credentials.

1. Update both the package version and the runtime version; date the changelog.
2. Run the release checks:

```sh
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check .
python -m mypy src
python -m build
python -m twine check dist/*
```

3. Install the built package in a clean consumer environment and verify its API.
4. Commit the reviewed changes on a release branch and publish them to `main`.
   The release workflow reruns checks, creates an annotated version tag and a
   GitHub release. Existing tags are never moved.
5. Approve the `pypi` job of the release workflow. It uploads the wheel and
   sdist built and checked in the same run with PyPI Trusted Publishing (OIDC,
   no token) and skips a version that is already on PyPI. One-time setup: on
   PyPI, add a trusted publisher for `link-console-sdk` (owner
   `linkmessengerme`, repository `console-sdk-python`, workflow `publish.yml`,
   environment `pypi`), and in the repository settings give the `pypi`
   environment a required reviewer.

   Manual fallback: upload the reviewed files with `python -m twine upload
   dist/*`, using the Link Messenger PyPI account's project-scoped token through
   `TWINE_USERNAME=__token__` and `TWINE_PASSWORD`. Never put credentials in
   source, shell history or repository files.
6. Verify both registry files and install the release from PyPI in a clean venv.

The workflow retains the built distributions as an artifact and uploads exactly
those files. An earlier OIDC upload failed with `invalid-publisher` because the
trusted publisher was not configured on PyPI yet; configure it before the first
release that relies on this job. Never overwrite an existing version.
