# Changelog

## [0.3.3](https://github.com/ragmoss/ragmoss/compare/v0.3.2...v0.3.3) (2026-12-29)


### Bug Fixes

* **cli+docs:** prompt for passwords instead of taking them via argv ([#57](https://github.com/ragmoss/ragmoss/issues/57)) ([19018e4](https://github.com/ragmoss/ragmoss/commit/19018e4be7728dae29baf2cdc918d0744015a609))
* **config+commands:** use auth_header file, add upload script, harmonize auth docs ([#44](https://github.com/ragmoss/ragmoss/issues/44)) ([5d8c44f](https://github.com/ragmoss/ragmoss/commit/5d8c44f2ec5cf3060754ac4312bbceee89f59161))
* **tests:** ignore mypy call-arg for _env_file in build_settings ([0c3ef48](https://github.com/ragmoss/ragmoss/commit/0c3ef48b137e722c819a87add8546cc130e4d002))
* **tests:** isolate tests from .env and normalize empty settings values ([#59](https://github.com/ragmoss/ragmoss/issues/59)) ([daf1a13](https://github.com/ragmoss/ragmoss/commit/daf1a1319459092d83673438db5d326719c08011))


### Documentation

* add CI-failure behaviour, develop direct-push rule, GHCR_PAT note ([728c5f0](https://github.com/ragmoss/ragmoss/commit/728c5f0059df6f72f186d295c695d2d084833872))
* describe Git Flow branching and release process ([29a3406](https://github.com/ragmoss/ragmoss/commit/29a340626058cfad8596fdbf51aec3d50ed6cfb3))
* drop GHCR_PAT from CONTRIBUTING, clarify no-release-PR case ([0c24c95](https://github.com/ragmoss/ragmoss/commit/0c24c95765dbf4c29a61845d56d9633e921972b5))
* finalize Git Flow + release-please setup, fix workflow comments ([6cd6f74](https://github.com/ragmoss/ragmoss/commit/6cd6f747076ef280229488f0c41545d26812a674))
* finalize Git Flow and commit-message conventions ([81677bd](https://github.com/ragmoss/ragmoss/commit/81677bdfeab3c7cb71aff8433d127724973e71b1))

## [0.3.2](https://github.com/ragmoss/ragmoss/compare/v0.3.1...v0.3.2) (2026-12-24)


### Bug Fixes

* drop max_request_body_size from serve run_kwargs (FastMCP.run rejects it) ([#40](https://github.com/ragmoss/ragmoss/issues/40)) ([bbc39e4](https://github.com/ragmoss/ragmoss/commit/bbc39e489c1e93533b082efed8ab6aa8f21fd5ec))

## [0.3.0](https://github.com/ragmoss/ragmoss/compare/v0.2.0...v0.3.0) (2026-12-24)


### Features

* add POST /upload endpoint for file uploads, drop base64 MCP tool ([#37](https://github.com/ragmoss/ragmoss/issues/37)) ([0ebfee2](https://github.com/ragmoss/ragmoss/commit/0ebfee259413f61f92a20f6702529c8ac86c2a25))

## 0.1.0 (2026-12-24)


### Features

* initial Ragmoss release (0.1.0) ([#9](https://github.com/ragmoss/ragmoss/issues/9)) ([36a9f62](https://github.com/ragmoss/ragmoss/commit/36a9f624a07922dce40946b34226789189fde343))
