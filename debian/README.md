Debian packaging. The package name equals the module name.

`control` is present and its `Depends` matches `requires.debian_packages` in
`MODULE.yaml`; `tests/test_manifest.py` fails if the two drift apart.

This is not yet a buildable package. Still to come, in the packaging ticket:
`changelog`, `rules`, `source/format`, `copyright`, and whatever `*.install` and
maintainer scripts are needed to place the module's files, create its service
account and its sudoers fragment, and leave the timer disabled — `dh_installsystemd`
enables and starts units by default, which contract rule 4.2 forbids, so `rules`
needs `--no-enable`.

`copyright` has to state the position on `LICENCE.TXT` precisely: it is the
BSD-3-Clause notice of the osync engine, which the module no longer ships but
which the published history still redistributes.
