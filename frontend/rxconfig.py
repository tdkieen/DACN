import reflex as rx
from reflex_base.plugins.sitemap import SitemapPlugin
from reflex_components_radix.plugin import RadixThemesPlugin

config = rx.Config(
    app_name="frontend",
    frontend_port=3000,
    backend_port=8001,
    plugins=[
        SitemapPlugin(),
        # Theme Radix sáng (trước đây đặt ở rx.App(theme=...), cách đó đã bị Reflex đánh dấu lỗi thời)
        RadixThemesPlugin(
            theme=rx.theme(
                appearance="light",
                has_background=True,
                accent_color="blue",
                gray_color="slate",
                radius="medium",
            )
        ),
    ],
)
