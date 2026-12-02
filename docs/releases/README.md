# v1.6.0 研究版与在线案例

研究版固定在标签 `v1.6.0`（提交 `883b1f9`），GitHub Release 提供该标签的源码及研究附件。槐街交互案例跟随 `main`，根据同四笔交易和原生观察在 GitHub Pages 展示。[v1.6.0 正式发布](https://github.com/brandon672/dax-counterexamples/releases/tag/v1.6.0) · [在线核对槐街账本](https://brandon672.github.io/dax-counterexamples/) · [下载离线案例](../huai-street/README.md)

## 更新在线案例

案例页有改动时，可在仓库根目录运行以下命令，核对演示与冻结记录。将核对过的页面更新推到 `main` 后，在 GitHub 的 **Actions → Publish the Huai Street case → Run workflow** 选择 `main`。工作流再次校验后将 `docs/huai-street/index.html` 部署到站点根目录。运行记录中的 **github-pages** 环境会给出部署地址。[Pages 工作流](../../.github/workflows/pages.yml)

```console
python studies/matrix-context/frozen/showcase.py --check
```

## 查看研究发布内容

发布说明记录了四份冻结账的结果、两页附录和首轮运行之前的两个提交。复核研究时使用 Release 对应的标签源码，复核讲解页时使用主分支中的离线 HTML。[发布说明原稿](v1.6.0.md) · [研究版复现命令](../../studies/matrix-context/frozen/README.md)
