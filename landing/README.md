# 主站落地页（单文件）

`https://ip777.work` 首页的源码：**一个 `index.html` 装下全部样式、脚本、图标**，不依赖任何框架、CDN、字体或第三方统计，只额外引用一张 `wechat-qr.png` 二维码。

| 文件 | 说明 |
|---|---|
| `index.html` | 落地页全部内容（内联 CSS / JS / SVG 图标 / 响应式） |
| `wechat-qr.png` | 联系卡里的微信二维码 |
| `robots.txt` | 允许抓取，屏蔽 `/stats/`，声明两条 sitemap |
| `sitemap.xml` | 落地页自身的站点地图（内容站的 sitemap 由 `build.py` 生成在 `docs/`） |
| `nginx.conf.example` | 配套 nginx 配置示例：80 强制 HTTPS、443 证书、gzip、缓存、裸 IP server，域名和 IP 已替换为示例值 |

## 页面里有什么

- Hero + 卖点卡片 + 套餐/价格 + 适用场景 + FAQ + 联系卡（微信 / QQ / 二维码一键复制）
- SEO：`<title>` / description / canonical / Open Graph / JSON-LD、`robots.txt`、`sitemap.xml`、百度与 Google 站点验证 meta、百度主动推送脚本
- 内链：导航与 CTA 指向 `/notes/` 内容站，页脚带 GitHub 开源仓库外链
- 隐私：不接第三方统计，所有资源自托管；`/stats/` 看板另开路径并加 HTTP Basic 鉴权

## 怎么改成你自己的

1. 把 `index.html` 里的品牌名、域名、文案、价格、联系方式（微信号 / QQ 号 / 二维码图片）替换掉
2. 把 `index.html` 第 6–7 行的百度 / Google 站点验证 `content` 换成你自己站长后台给的，或者整行删掉；第 8 行附近的百度推送脚本同理
3. `robots.txt`、`sitemap.xml` 里的 `ip777.work` 全部换成你的域名
4. 部署：

```bash
# 本地改完直接传
rsync -avz --exclude 'nginx.conf.example' --exclude 'README.md' ./ root@<你的服务器>:/var/www/ip777.work/
```

5. nginx：参考 `nginx.conf.example`，把域名、IP、证书路径替换后放到 `/etc/nginx/conf.d/`，`nginx -t && systemctl reload nginx`；HTTPS 证书用 `certbot --nginx -d 你的域名` 签发
6. 看板：把 `dashboard/build.py` 生成的 `dashboard.html` 放到 `/var/www/ip777.work/stats/index.html`，并给 `/stats/` 加 Basic 鉴权（示意）：

```nginx
location /stats/ {
    auth_basic "stats";
    auth_basic_user_file /etc/nginx/.htpasswd_stats;
    add_header X-Robots-Tag "noindex, nofollow" always;
    add_header Cache-Control "no-store" always;
    try_files $uri $uri/ /stats/index.html;
}
```

> 这个目录是本站的业务页，开源出来主要给做同类海外住宅 IP / 跨境服务落地页的人参考结构和 nginx 配法；品牌文案和二维码请换成你自己的再用。
