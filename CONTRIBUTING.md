# Contributing to wau-python-sdk

Thanks for your interest in improving the WAU Python SDK. This document explains how to set up a
development environment, the standards your change is expected to meet, and how to get it merged.

*[中文版本见文末](#中文贡献指南).*

---

## Code of Conduct

This project follows the [Contributor Covenant](https://www.contributor-covenant.org/). By
participating, you agree to uphold it. In short:

- Be respectful and constructive. Critique code, not people.
- Assume good faith. Maintainers and contributors are working with incomplete context.
- No harassment, discrimination, or personal attacks of any kind.
- Keep discussion technical and on-topic in issues and pull requests.

Report unacceptable behaviour to the maintainers at `liuhaoshi888@gmail.com`. Reports are handled
confidentially.

---

## Development Setup

The SDK requires **Python 3.10 or newer** and is tested against 3.10, 3.11, 3.12, and 3.13.

```bash
git clone https://github.com/XploreAlpha/wau-python-sdk.git
cd wau-python-sdk

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -e ".[dev]"
```

The `dev` extra installs `pytest`, `pytest-asyncio`, `pytest-cov`, `ruff`, `mypy`, and `respx`
(used to mock `httpx` transports).

Verify the install:

```bash
python -c "import wau_sdk; print(wau_sdk.__version__)"
```

### Repository layout

| Path | Contents |
|---|---|
| `src/wau_sdk/` | Library source; the only importable package |
| `src/wau_sdk/bot/` | 8 bot platform integrations plus the shared `common/` contract |
| `tests/` | Unit tests, mirroring the source layout |
| `tests/contract/` | 5-scenario golden contract tests shared with the other WAU SDKs |
| `examples/` | Runnable example scripts |
| `docs/` | Long-form guides |

---

## Running Tests

The suite is fast — it mocks all network I/O and needs no running kernel.

```bash
pytest tests/
```

Useful variations:

```bash
pytest tests/ -v                                  # verbose
pytest tests/test_mcp_client.py                   # a single file
pytest tests/ -k "circuit"                        # by keyword
pytest tests/ -m contract                         # 5-scenario contract tests only
pytest tests/ --cov=wau_sdk --cov-report=term     # with coverage
```

At the time of writing the suite is **308 tests across 27 files**, all passing.

### Coverage

CI enforces a coverage floor with `--cov-fail-under=80`.

> **Known gap:** measured coverage is currently **69%**, below that floor. New tests are very
> welcome, particularly for `mcp_streaming`, the bot platform modules, and the async client paths.
> If your PR touches code in a poorly covered module, please add tests for it.

### Writing tests

- Put tests in `tests/`, mirroring the module path of the code under test.
- Mock HTTP with `respx` or `httpx.MockTransport`; never make real network calls.
- `asyncio_mode = "auto"` is set, so `async def test_*` functions need no extra decorator.
- Register any new marker in `[tool.pytest.ini_options]` — `--strict-markers` is on.

---

## Linting

Three checks must pass before a PR can be merged. CI runs all of them.

```bash
ruff check src/           # lint
ruff format --check src/  # formatting
mypy --strict src/        # static types
```

To apply formatting fixes automatically:

```bash
ruff format src/ tests/
ruff check --fix src/ tests/
```

Configuration lives in `pyproject.toml`: line length 100, target `py310`, rule set
`E, F, W, I, N, UP, B, C4, SIM`. CI runs these commands against both `src/` and `tests/`, so keep
test files clean too.

---

## Type Hints Policy

**Type hints are required on every pull request.** This is not optional, and it is the most common
reason a PR gets sent back.

The package is distributed as a typed package under [PEP 561](https://peps.python.org/pep-0561/),
and carries the `Typing :: Typed` classifier in `pyproject.toml`. Downstream users run `mypy`
against our public API and rely on the annotations being complete and correct.

Rules:

1. **Annotate every public function, method, and module-level constant** — parameters and return
   types both. `-> None` on procedures is required, not implied.
2. **`mypy --strict src/` must pass with zero errors.** Strict mode is enabled in `pyproject.toml`
   with `warn_unused_ignores` and `warn_return_any`.
3. **No bare `Any` in public signatures.** If a value is genuinely dynamic, use a `TypeVar`, a
   `Protocol`, or an explicit union. `Any` in private helpers is tolerated where unavoidable.
4. **No `# type: ignore` without a reason.** Write `# type: ignore[error-code]  # why`, and prefer
   fixing the underlying type over silencing it.
5. **Use modern syntax.** Target is 3.10+, so write `str | None` rather than `Optional[str]` and
   `list[str]` rather than `List[str]`. The `UP` ruff rules enforce this.
6. **DTOs are `@dataclass`, not Pydantic.** This is deliberate — DTO field names are byte-equal
   across all WAU SDKs and must not acquire validation behaviour that the other SDKs lack.

### py.typed marker

PEP 561 requires a `py.typed` marker file inside the package directory for type checkers to read
the inline annotations of an *installed* distribution.

> **Known gap:** `src/wau_sdk/py.typed` does not currently exist, even though `pyproject.toml`
> declares the `Typing :: Typed` classifier. Until it is added, downstream `mypy` runs will silently
> skip this package's types. Adding the empty marker file — and confirming that hatchling includes
> it in the wheel — is a welcome, well-scoped first contribution.

### Other tracked gaps

- Five bot platform sub-packages (`slack`, `feishu`, `qq`, `dingtalk`, `email`) have no
  `__init__.py`, so they resolve as PEP 420 namespace packages and their classes must be imported
  from the deeper `wau_sdk.bot.<platform>.bot` path. The other three platforms re-export from
  `__init__.py`. Unifying this is a breaking-ish change to import paths and should be discussed in
  an issue first.
- `__version__` in `src/wau_sdk/__init__.py` and the default `user_agent` string in
  `src/wau_sdk/_options.py` are not currently kept in sync with the version in `pyproject.toml`.
  See [Version Sync Policy](#version-sync-policy).

---

## Commit Message Convention

This repository uses [Conventional Commits](https://www.conventionalcommits.org/).

```
<type>(<scope>): <subject>

[optional body]

[optional footer]
```

**Types:** `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`, `revert`.

**Scope** is the module or subsystem touched — for example `sdk`, `mcp`, `ucp`, `bot`, `bot/common`,
`auth`, `retry`, `circuit`, `changelog`.

Examples drawn from this repository's history:

```
feat(mcp): add SSE streaming client (D89.A.6)
feat(bot/common): add bot_uuid field (v1.3.0 W7.1, D78/D79/D80 additive)
docs(changelog): M11 W8 (2026-07-08) v1.0.0 Phoenix unreleased
```

Guidelines:

- Keep the subject in the imperative mood and under ~72 characters.
- Reference the relevant WAU decision record (`D13`, `D60`, `D78`, …) in the subject or body when
  the change implements one.
- Breaking changes must include a `BREAKING CHANGE:` footer and require a minor version bump under
  the lockstep policy below.

---

## Pull Request Process

1. **Open an issue first** for anything larger than a bug fix or docs tweak, so the design and its
   cross-SDK implications can be agreed before you write code.
2. **Branch from `main`** using a descriptive name: `feat/mcp-batch-tools`, `fix/retry-4xx`.
3. **Keep the PR focused.** One logical change per PR. Unrelated refactors belong in their own PR.
4. **Add tests.** Bug fixes need a regression test that fails before your change; features need
   coverage of the happy path and the error paths.
5. **Update the docs.** If you change public API, update `API.md`, both READMEs, and add a
   `CHANGELOG.md` entry under the current unreleased heading.
6. **Run the full local gate** before pushing:

   ```bash
   ruff check src/ tests/
   ruff format --check src/ tests/
   mypy --strict src/
   pytest tests/
   ```

7. **Fill in the PR description** — what changed, why, how you verified it, and any decision record
   it implements.
8. **Confirm CI is green.** The matrix covers 4 Python versions × 2 operating systems; a failure on
   any cell blocks the merge.
9. **Respond to review.** Push follow-up commits rather than force-pushing during review, so
   reviewers can see the incremental diff.

### Cross-SDK changes

If your change touches a DTO field name, a JSON-RPC envelope, or wire behaviour, it affects
`wau-go-sdk`, `wau-typescript-sdk`, and `wau-rust-sdk` too. Per decision D13 these must stay
byte-equal. Say so explicitly in the PR description and link the sibling PRs — a Python-only wire
change will not be merged.

---

## Version Sync Policy

`wau-python-sdk` is one of the **WAU 19 repositories**, which are released in **lockstep**: the
kernel and every language SDK share a single version number. A user running `wau-sdk==1.3.4` must be
able to assume wire compatibility with kernel 1.3.4 and with 1.3.4 of every sibling SDK.

Consequences for contributors:

- **Do not bump the version in a feature PR.** Version bumps are made by maintainers as part of a
  coordinated release across all 19 repositories.
- **Additive changes only within a patch series**, per decision D60. New fields and new modules are
  fine; removing or renaming an existing public API is not.
- **Wire-format changes require sibling PRs** in the other SDKs, landed together.
- **Every change needs a `CHANGELOG.md` entry** describing the user-visible effect and citing the
  decision record it implements.

When a release does happen, the version must be updated in every location that carries it:

| Location | Field |
|---|---|
| `pyproject.toml` | `[project] version` |
| `src/wau_sdk/__init__.py` | `__version__` |
| `src/wau_sdk/_options.py` | `ClientOptions.user_agent` default |
| `CHANGELOG.md` | New release heading |
| `README.md` / `README.zh-CN.md` | `pip install` pin and the Versioning section |

See `RELEASING.md` for the full maintainer release checklist.

---

## License

By contributing, you agree that your contributions will be licensed under the
[MIT License](LICENSE) that covers this project.

---
---

## 中文贡献指南

感谢你有兴趣改进 WAU Python SDK。本节是上文的中文版本,说明如何搭建开发环境、你的改动需要满足
哪些标准,以及如何完成合并。

### 行为准则

本项目遵循 [Contributor Covenant](https://www.contributor-covenant.org/) 行为准则。参与即表示
你同意遵守。简而言之:

- 保持尊重与建设性。评判代码,而非评判人。
- 默认善意。维护者与贡献者掌握的上下文都是不完整的。
- 禁止任何形式的骚扰、歧视或人身攻击。
- Issue 与 PR 中的讨论请保持技术性与切题。

如遇不当行为,请发送邮件至 `liuhaoshi888@gmail.com` 举报,我们会保密处理。

### 开发环境搭建

本 SDK 要求 **Python 3.10 及以上**,并在 3.10、3.11、3.12、3.13 上做过测试。

```bash
git clone https://github.com/XploreAlpha/wau-python-sdk.git
cd wau-python-sdk

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -e ".[dev]"
```

`dev` 附加依赖会安装 `pytest`、`pytest-asyncio`、`pytest-cov`、`ruff`、`mypy` 以及 `respx`
(用于 mock `httpx` transport)。

### 运行测试

测试套件很快 —— 所有网络 I/O 都被 mock,无需运行内核。

```bash
pytest tests/
```

常用变体:

```bash
pytest tests/ -v                                  # 详细输出
pytest tests/test_mcp_client.py                   # 单个文件
pytest tests/ -k "circuit"                        # 按关键字过滤
pytest tests/ -m contract                         # 只跑 5 场景契约测试
pytest tests/ --cov=wau_sdk --cov-report=term     # 带覆盖率
```

截至撰写时,套件共 **27 个文件、308 个测试**,全部通过。

> **已知缺口:** CI 通过 `--cov-fail-under=80` 强制 80% 覆盖率下限,但当前实测覆盖率为 **69%**,
> 低于该门槛。非常欢迎补充测试,尤其是 `mcp_streaming`、各 bot 平台模块与异步客户端路径。

### 代码检查

合并前必须通过以下三项检查,CI 会全部执行:

```bash
ruff check src/           # lint
ruff format --check src/  # 格式
mypy --strict src/        # 静态类型
```

自动修复格式:

```bash
ruff format src/ tests/
ruff check --fix src/ tests/
```

配置位于 `pyproject.toml`:行宽 100,目标 `py310`,规则集 `E, F, W, I, N, UP, B, C4, SIM`。
CI 会对 `src/` 与 `tests/` 同时执行,因此测试文件也要保持整洁。

### 类型标注策略

**每个 PR 都必须带类型标注**,这不是可选项,也是 PR 被打回的最常见原因。

本包按 [PEP 561](https://peps.python.org/pep-0561/) 作为「typed package」分发,并在
`pyproject.toml` 中声明了 `Typing :: Typed` 分类器。下游用户会对我们的公开 API 跑 `mypy`,
依赖标注的完整性与正确性。

规则:

1. **为每个公开函数、方法与模块级常量标注类型** —— 参数与返回值都要。过程函数的 `-> None`
   必须显式写出。
2. **`mypy --strict src/` 必须零错误。** 严格模式已在 `pyproject.toml` 中开启,并启用了
   `warn_unused_ignores` 与 `warn_return_any`。
3. **公开签名中禁止裸 `Any`。** 若值确实是动态的,请使用 `TypeVar`、`Protocol` 或显式联合类型。
   私有辅助函数中不可避免时可以容忍。
4. **`# type: ignore` 必须写明理由**,格式为 `# type: ignore[error-code]  # 原因`,并优先修复
   根本类型问题而非直接屏蔽。
5. **使用现代语法。** 目标为 3.10+,请写 `str | None` 而非 `Optional[str]`,写 `list[str]`
   而非 `List[str]`。ruff 的 `UP` 规则会强制这一点。
6. **DTO 使用 `@dataclass` 而非 Pydantic。** 这是刻意设计:DTO 字段名在所有 WAU SDK 之间
   字节级一致,不能引入其他 SDK 不具备的校验行为。

**py.typed 标记文件:** PEP 561 要求包目录内存在 `py.typed` 标记文件,类型检查器才会读取
*已安装* 发行包的内联标注。

> **已知缺口:** `src/wau_sdk/py.typed` 目前并不存在,尽管 `pyproject.toml` 已声明
> `Typing :: Typed` 分类器。在补上之前,下游 `mypy` 会静默跳过本包的类型。补上这个空标记文件
> 并确认 hatchling 会将其打进 wheel,是一个范围清晰、非常适合新手的贡献。

**其他已记录的缺口:** 五个 bot 平台子包(`slack`、`feishu`、`qq`、`dingtalk`、`email`)缺少
`__init__.py`,因此它们以 PEP 420 命名空间包的形式解析,其类必须从更深的
`wau_sdk.bot.<platform>.bot` 路径导入;另外三个平台则在 `__init__.py` 中做了重导出。
统一这一点会改动导入路径,请先开 issue 讨论。

### 提交信息规范

本仓库使用 [Conventional Commits](https://www.conventionalcommits.org/)。

```
<type>(<scope>): <subject>

[可选正文]

[可选脚注]
```

**类型:** `feat`、`fix`、`docs`、`test`、`refactor`、`perf`、`build`、`ci`、`chore`、`revert`。

**scope** 为改动的模块或子系统,例如 `sdk`、`mcp`、`ucp`、`bot`、`bot/common`、`auth`、`retry`、
`circuit`、`changelog`。

要点:

- subject 使用祈使语气,长度控制在 72 字符以内。
- 若改动实现了某条 WAU 决策记录(`D13`、`D60`、`D78` 等),请在 subject 或正文中引用。
- 破坏性变更必须带 `BREAKING CHANGE:` 脚注,并按下文 lockstep 策略提升 minor 版本号。

### Pull Request 流程

1. **先开 issue** —— 除 bug 修复与文档微调外,都应先讨论设计及其跨 SDK 影响,再动手写代码。
2. **从 `main` 拉分支**,使用描述性命名:`feat/mcp-batch-tools`、`fix/retry-4xx`。
3. **保持 PR 聚焦。** 一个 PR 只做一件事,无关重构请另开 PR。
4. **补充测试。** bug 修复需要一个在改动前会失败的回归测试;新功能需覆盖正常路径与错误路径。
5. **更新文档。** 若改动公开 API,请同步更新 `API.md`、两份 README,并在 `CHANGELOG.md` 当前
   未发布标题下新增条目。
6. **推送前在本地跑完整检查:**

   ```bash
   ruff check src/ tests/
   ruff format --check src/ tests/
   mypy --strict src/
   pytest tests/
   ```

7. **填写 PR 描述** —— 改了什么、为什么改、如何验证,以及实现了哪条决策记录。
8. **确认 CI 全绿。** 矩阵覆盖 4 个 Python 版本 × 2 个操作系统,任一格失败都会阻塞合并。
9. **响应评审。** 评审期间请追加提交而非 force-push,便于评审者查看增量 diff。

**跨 SDK 改动:** 若你的改动涉及 DTO 字段名、JSON-RPC 信封或 wire 行为,则同时影响
`wau-go-sdk`、`wau-typescript-sdk` 与 `wau-rust-sdk`。按 D13 决策,它们必须保持字节级一致。
请在 PR 描述中明确说明并链接兄弟 PR —— 仅改 Python 的 wire 变更不会被合并。

### 版本同步策略

`wau-python-sdk` 是 **WAU 19 仓库**之一,采用 **lockstep 同步发版**:内核与所有语言 SDK 共用
同一个版本号。用户使用 `wau-sdk==1.3.4` 时,必须能够假定它与 1.3.4 版内核以及 1.3.4 版的所有
兄弟 SDK 在 wire 层兼容。

对贡献者的影响:

- **不要在功能 PR 中修改版本号。** 版本提升由维护者在 19 个仓库协调发版时统一进行。
- **补丁系列内只做增量改动**(依据 D60 决策)。可以新增字段与模块,但不得移除或重命名既有公开 API。
- **wire 格式变更需要兄弟 PR** 在其他 SDK 中同步落地。
- **每个改动都需要 `CHANGELOG.md` 条目**,描述用户可见的影响并引用对应决策记录。

真正发版时,以下所有位置的版本号都必须同步更新:

| 位置 | 字段 |
|---|---|
| `pyproject.toml` | `[project] version` |
| `src/wau_sdk/__init__.py` | `__version__` |
| `src/wau_sdk/_options.py` | `ClientOptions.user_agent` 默认值 |
| `CHANGELOG.md` | 新的发布标题 |
| `README.md` / `README.zh-CN.md` | `pip install` 版本锁定与「版本策略」小节 |

完整的维护者发版清单见 `RELEASING.md`。

### 许可证

贡献代码即表示你同意你的贡献将按本项目的 [MIT 许可证](LICENSE) 授权。
