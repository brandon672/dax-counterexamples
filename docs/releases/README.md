# 发布槐街案例和 v1.6.0

槐街案例跟随主分支的展示文档，研究版固定在标签 `v1.6.0`（`883b1f9`）。首次公开时可在同一仓库开放案例站点，并为研究标签创建一条 Release。

## 连接仓库

在目标 GitHub 仓库的 **Code** 菜单复制实际的克隆地址。如果本地没有 `origin`，用 `git remote add origin <复制的克隆地址>` 连接。将主分支和已有研究标签推送到目标仓库：

```console
git push -u origin main
git push origin refs/tags/v1.6.0
```

## 发布网页版案例

在 GitHub 的 **Settings → Pages → Build and deployment → Source** 选 **GitHub Actions**。打开 **Actions → Publish the Huai Street case → Run workflow**，选择 `main`。这项工作流显式触发，把仓库中的 `docs/huai-street/index.html` 放到站点根目录。首次部署完成后，从运行的 **github-pages** 环境打开实际站点，把这个网址填到仓库 **About → Website**。平时也可从仓库浏览或下载同一案例。[GitHub Pages 自定义工作流文档](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)

## 创建首条 Release

在 **Releases → Draft a new release** 选择已有的 `v1.6.0` 标签。标题填写 **v1.6.0 · 四本冻结账本的毛利率复核**，粘贴本目录内的发布正文，将标签版本的 `paper/MATRIX-STUDY.pdf` 作为附件上传并发布。GitHub 自动提供该标签的源码 ZIP 和 tar.gz。[发布正文](v1.6.0.md) · [GitHub Release 说明](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)

已登录 GitHub CLI 的维护者也可以在仓库根目录完成同一操作，`--verify-tag` 会检查远端已有此标签。[GitHub CLI 参数](https://cli.github.com/manual/gh_release_create)

```console
gh release create v1.6.0 paper/MATRIX-STUDY.pdf --verify-tag --title "v1.6.0 · 四本冻结账本的毛利率复核" --notes-file docs/releases/v1.6.0.md
```
