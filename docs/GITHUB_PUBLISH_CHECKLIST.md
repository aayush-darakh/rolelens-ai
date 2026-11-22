# RoleLens AI GitHub publication checklist

Use this checklist to approve a future **source-code release**. The current demo runs on loopback with a configured fictional identity. Publishing source on GitHub and deploying the running application are separate decisions. [Recorded release boundaries](RELEASE_READINESS.md#public-deployment-requirements)

## Owner review before first publication

1. [ ] **Review intended source and assets.** Include the app, checked-in synthetic data and benchmark, migrations, tests, Docker configuration, environment templates, and public docs. Exclude generated builds, model weights, backups, dependencies, and editor-local state.
2. [ ] **Confirm ignore coverage.** Check the actual `.env` and `frontend/.env.local` paths with `git check-ignore`. Check caches, virtual environments, model files, private keys, and backup paths. Confirm `.env.example` files remain eligible and contain placeholders.
3. [ ] **Scan content and history for credentials.** Review Git-eligible files, the index, and any branch history and local Git objects. Keep scan reports and secret values private. If a real credential is found, pause publication, rotate or revoke it, and review any history cleanup with the owner before taking further action.
4. [ ] **Review all screenshots at full size.** Check for credentials, unrelated tabs, private workspace details, and personal data. Keep only the genuine captures from the fictional demo. [README screenshots](../README.md#screenshots)
5. [ ] **Check portable paths and links.** Remove user-specific absolute paths and private identifiers from public docs. Resolve relative links, image links, and setup references from a clean checkout.
6. [ ] **Choose a license.** Confirm rights to the code, documentation, screenshots, and packaged artifacts. Have the owner select the license before a public source release.
7. [ ] **Review dependency and image findings.** Review the applicable Debian, bundled npm, and Go standard-library advisories and the incomplete assembled backend image scan. Track remediation and recheck pinned components. [Image review](RELEASE_READINESS.md#portfolio-dependency-review)
8. [ ] **Disclose the demo boundary.** Keep the fixed fictional identity, loopback access, disabled live LLM calls, provisional labels, and synthetic benchmark scope visible in the README and project description.
9. [ ] **Review Git status.** Verify the current branch, intended changes, existing refs, and the contents of the index. Make sure only approved files are considered for the first commit.
10. [ ] **Confirm the remote and repository visibility.** Check remote names locally, confirm the correct owner and destination, and preserve existing remote settings. Keep URLs with embedded credentials out of shared logs.
11. [ ] **Review the intended first commit.** After the owner approves preparing it, inspect the proposed file list and diff, including build and migration instructions, synthetic data, screenshots, and license choice. Resolve secrets, private paths, and unexpected large files first.
12. [ ] **Obtain explicit owner approval before creating or pushing a public repository.** Confirm the destination, visibility, exact commit, and approved portfolio copy. The GitHub description and tags are drafts. [Metadata draft](PORTFOLIO_SUMMARY.md#github-metadata-draft)

Read-only checks from the repository root can support that review.

```powershell
git status --short --branch
git check-ignore -- .env frontend/.env.local
git ls-files --cached --others --exclude-standard
git remote
git diff --check
git diff --cached --name-status
```

## Keep the running demo local

Public interactive deployment remains blocked until the app has authentication, profile and conversation authorization, least-privilege database access, secure transport and sessions, and validated image advisory remediation. The project also needs appropriate monitoring and limits for public traffic. Source publication does not change these requirements. [Complete public deployment checklist](RELEASE_READINESS.md#public-deployment-requirements)
