# Code signing policy

*Português: esta é a política de assinatura de código da CANETA, exigida pelo programa gratuito da SignPath Foundation. Ela diz o que é assinado, quem aprova cada assinatura, como o binário é gerado e o que o programa envia pela rede.*

Free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org).

> **Status:** application to the SignPath Foundation open-source program in progress. Until it is approved, Windows releases are **not** signed. Each release still ships a `SHA256SUMS.txt` and a GitHub build-provenance attestation (see [Verifying a download](#verifying-a-download)).

## What is signed

Only Windows binaries built from this repository by its own build scripts:

| Artifact | Built by |
|---|---|
| `CANETA-Instalador-Windows.exe` (graphical installer) | [`scripts/build_release.py`](scripts/build_release.py) → PyInstaller, from [`packaging/installer_gui.py`](packaging/installer_gui.py) |

Nothing built outside the release workflow is signed, and no third-party binary is signed with the project's certificate. The installer contains only the Python runtime and standard library (bundled by PyInstaller), the project icon and `uv_pin.json`. It does not bundle CANETA itself or uv: both are downloaded during installation (see [Privacy policy](#privacy-policy)).

## How releases are built

1. A maintainer pushes a tag `v<version>` that matches `version` in [`pyproject.toml`](pyproject.toml).
2. [`.github/workflows/release.yml`](.github/workflows/release.yml) runs on a GitHub-hosted Windows runner. It runs the linter and tests, builds the release with `scripts/build_release.py`, submits the `.exe` to SignPath for signing, writes `SHA256SUMS.txt`, creates a build-provenance attestation, and uploads everything to the [GitHub Release](https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/releases) for that tag.
3. Every signing request is approved manually by an approver (below) in SignPath. Locally built binaries are never signed.

## Team roles

All team members use multi-factor authentication on GitHub and on SignPath.

| Role | Members | Responsibility |
|---|---|---|
| Committers (authors) | [Lucas Gouveia Omena Lopes (@SEU-USUARIO-GITHUB)](https://github.com/SEU-USUARIO-GITHUB) | Trusted to change the source code without additional review |
| Reviewers | [Lucas Gouveia Omena Lopes (@SEU-USUARIO-GITHUB)](https://github.com/SEU-USUARIO-GITHUB) | Review every pull request from non-committers before it is merged |
| Approvers | [Lucas Gouveia Omena Lopes (@SEU-USUARIO-GITHUB)](https://github.com/SEU-USUARIO-GITHUB) | Approve each signing request and decide whether a release may be signed |

Current list of people with write access: [repository collaborators](https://github.com/orgs/Ciencia-de-Mundo-Aberto/people).

## Privacy policy

CANETA runs on the user's own computer and listens only on `127.0.0.1`. It has **no telemetry, analytics or crash reporting** and creates no account. It does not transfer information to other networked systems unless the user or the installer requests it, as listed below.

**During installation** (the graphical installer, `install.ps1`, `install.sh`):

- downloads uv from its official GitHub releases (version pinned and checked by SHA256 in the graphical installer);
- downloads CANETA's source from this GitHub repository at the release tag;
- through uv, downloads a Python runtime and the Python packages CANETA depends on (from GitHub and the Python Package Index);
- only if the user ticks the option: downloads the meaning-based search model (`minishlab/potion-multilingual-128M`, ≈0.5 GB, from Hugging Face) and the OCR package.

**While CANETA is used**, only as a result of the user's own choices:

- **AI provider chosen by the user** in Settings: the text of the section being worked on, the user's instructions and the retrieved sources are sent to that provider (Anthropic, OpenAI or NVIDIA NIM APIs with the user's own key; the Claude or Codex command-line tools installed by the user; or a local Ollama server, which stays on the computer). With the "no AI" mode, nothing is sent to any AI provider. Each AI call (provider, model, hash of the text sent) is recorded in the project.
- **Journal fees**: when you open the journal page, the ISSNs of the suggested journals are sent to DOAJ to check that they are still free. Your text is not sent.
- **Literature search**: search terms are sent to SciELO, DOAJ, LA Referencia and Oasisbr, and open-access full texts are downloaded from the publishers' sites to compare results.
- **Authors**: ORCID iDs entered by the user are looked up on ORCID.
- **Journal templates**: the template of the journal the user picks is downloaded from that journal's website.
- **Grammar checking (LanguageTool)**: **off by default**. If the user turns on the public service, the section text is sent to `api.languagetool.org`; the user can instead point CANETA to their own LanguageTool server.

API keys are stored in the operating system's credential store (Windows Credential Manager, macOS Keychain) when available. Manuscripts stay in `Documents/CANETA` and in the `.caneta` checkpoint files the user saves. The privacy policies of the AI provider and services the user chooses apply to the data sent to them.

## System changes made by the installer

The Windows installer, as shown on its first screen:

- puts `uv.exe` in `%USERPROFILE%\.local\bin` and adds that folder to the **user** `PATH` (no administrator rights, no system-wide changes);
- installs CANETA as a uv tool in the user profile;
- creates a Start Menu shortcut and, if the box is ticked, a Desktop shortcut.

## Uninstalling

```powershell
uv tool uninstall caneta
```

Then, to remove everything else:

- delete the shortcuts `CANETA.lnk` from the Start Menu (`%APPDATA%\Microsoft\Windows\Start Menu\Programs`) and the Desktop, and the folder `%LOCALAPPDATA%\CANETA` (icon);
- delete `%USERPROFILE%\.caneta` (settings and the optional search model);
- optionally, uninstall uv: `uv cache clean`, then delete `uv.exe`, `uvx.exe` and `uvw.exe` from `%USERPROFILE%\.local\bin`.

Manuscripts in `Documents\CANETA` are never removed automatically.

## Verifying a download

Compare the file with `SHA256SUMS.txt` from the same release:

```powershell
Get-FileHash .\CANETA-Instalador-Windows.exe -Algorithm SHA256
```

and check that it was built by this repository's release workflow (requires the [GitHub CLI](https://cli.github.com)):

```powershell
gh attestation verify .\CANETA-Instalador-Windows.exe -R Ciencia-de-Mundo-Aberto/CANETA_LATAM
```

Once signing is active, the file's *Properties → Digital Signatures* tab shows **SignPath Foundation** as the signer.
