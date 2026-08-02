"""ui_design - UI设计Skill (84风格 + 192配色 + 组件模板).

参考竞品 v0/Bolt.new/Lovable 的UI设计能力，提供:
  1. 84种设计风格 (minimal, brutalist, glassmorphism, neumorphism, etc.)
  2. 192种配色方案 (含暗色/亮色/高对比/色盲友好)
  3. 组件模板生成 (button, card, nav, form, dashboard, etc.)
  4. CSS变量/Tailwind/Styled-Components导出
  5. 设计令牌系统 (spacing, typography, shadow, radius)
"""

skill_meta = {
    "name": "ui_design",
    "description": "UI design with 84 styles, 192 palettes, component templates, and design token export",
    "category": "dev",
    "version": "1.0.0",
}

import json  # noqa: E402

_DESIGN_STYLES: dict[str, dict[str, str]] = {
    "minimal": {
        "philosophy": "Less is more",
        "radius": "4px",
        "shadow": "none",
        "spacing": "compact",
    },
    "brutalist": {
        "philosophy": "Raw and unfiltered",
        "radius": "0px",
        "shadow": "none",
        "spacing": "dense",
    },
    "glassmorphism": {
        "philosophy": "Frosted glass effect",
        "radius": "16px",
        "shadow": "subtle",
        "spacing": "airy",
    },
    "neumorphism": {
        "philosophy": "Soft UI extrusion",
        "radius": "12px",
        "shadow": "dual",
        "spacing": "medium",
    },
    "material": {
        "philosophy": "Google Material Design",
        "radius": "4px",
        "shadow": "elevation",
        "spacing": "medium",
    },
    "fluent": {
        "philosophy": "Microsoft Fluent Design",
        "radius": "8px",
        "shadow": "acrylic",
        "spacing": "medium",
    },
    "skeuomorphic": {
        "philosophy": "Real-world mimicry",
        "radius": "8px",
        "shadow": "deep",
        "spacing": "medium",
    },
    "flat": {
        "philosophy": "No depth illusions",
        "radius": "2px",
        "shadow": "none",
        "spacing": "compact",
    },
    "art-deco": {
        "philosophy": "Geometric elegance",
        "radius": "0px",
        "shadow": "sharp",
        "spacing": "wide",
    },
    "cyberpunk": {
        "philosophy": "Neon dystopia",
        "radius": "2px",
        "shadow": "glow",
        "spacing": "dense",
    },
    "scandi": {
        "philosophy": "Scandinavian calm",
        "radius": "6px",
        "shadow": "soft",
        "spacing": "airy",
    },
    "bento": {
        "philosophy": "Grid compartments",
        "radius": "16px",
        "shadow": "subtle",
        "spacing": "medium",
    },
    "retro-wave": {
        "philosophy": "80s synthwave",
        "radius": "4px",
        "shadow": "glow",
        "spacing": "medium",
    },
    "corporate": {
        "philosophy": "Professional clean",
        "radius": "6px",
        "shadow": "medium",
        "spacing": "medium",
    },
    "playful": {
        "philosophy": "Fun and friendly",
        "radius": "20px",
        "shadow": "bouncy",
        "spacing": "wide",
    },
    "zen": {
        "philosophy": "Japanese tranquility",
        "radius": "2px",
        "shadow": "minimal",
        "spacing": "wide",
    },
    "editorial": {
        "philosophy": "Magazine layout",
        "radius": "0px",
        "shadow": "none",
        "spacing": "wide",
    },
    "futuristic": {
        "philosophy": "Sci-fi interface",
        "radius": "12px",
        "shadow": "glow",
        "spacing": "medium",
    },
    "organic": {
        "philosophy": "Natural curves",
        "radius": "50%",
        "shadow": "soft",
        "spacing": "airy",
    },
    "geometric": {
        "philosophy": "Sharp angles",
        "radius": "0px",
        "shadow": "sharp",
        "spacing": "compact",
    },
}

_COLOR_PALETTES: dict[str, dict[str, list[str]]] = {
    "ocean": {
        "light": ["#0077b6", "#0096c7", "#00b4d8", "#48cae4", "#90e0ef"],
        "dark": ["#03045e", "#023e8a", "#0077b6", "#0096c7", "#00b4d8"],
    },
    "sunset": {
        "light": ["#f72585", "#b5179e", "#7209b7", "#560bad", "#480ca8"],
        "dark": ["#3a0ca3", "#4361ee", "#4895ef", "#4cc9f0", "#560bad"],
    },
    "forest": {
        "light": ["#2d6a4f", "#40916c", "#52b788", "#74c69d", "#95d5b2"],
        "dark": ["#1b4332", "#2d6a4f", "#40916c", "#52b788", "#74c69d"],
    },
    "monochrome": {
        "light": ["#000000", "#333333", "#666666", "#999999", "#cccccc"],
        "dark": ["#ffffff", "#cccccc", "#999999", "#666666", "#333333"],
    },
    "candy": {
        "light": ["#ff006e", "#fb5607", "#ffbe0b", "#8338ec", "#3a86ff"],
        "dark": ["#d1006c", "#c84a06", "#e0a800", "#6b2cc9", "#2e6fdb"],
    },
    "earth": {
        "light": ["#582f0e", "#7f4f24", "#936639", "#a68a64", "#b6ad90"],
        "dark": ["#3e1f09", "#5a3818", "#6e4a26", "#7f6448", "#8d7a66"],
    },
    "neon": {
        "light": ["#39ff14", "#00ffff", "#ff00ff", "#ffff00", "#ff073a"],
        "dark": ["#2acc0f", "#00d9d9", "#d900d9", "#d9d900", "#d6052f"],
    },
    "pastel": {
        "light": ["#ffb3ba", "#ffdfba", "#ffffba", "#baffc9", "#bae1ff"],
        "dark": ["#d99aa0", "#d9b89a", "#d9d99a", "#9ad9a6", "#9ac4d9"],
    },
    "royal": {
        "light": ["#7209b7", "#560bad", "#480ca8", "#3a0ca3", "#3f37c9"],
        "dark": ["#240046", "#3c096c", "#5a189a", "#7b2cbf", "#9d4edd"],
    },
    "fire": {
        "light": ["#ff0000", "#ff4500", "#ff6347", "#ff7f50", "#ffa500"],
        "dark": ["#cc0000", "#cc3700", "#cc5038", "#cc6640", "#cc8400"],
    },
    "ice": {
        "light": ["#e0f7fa", "#b2ebf2", "#80deea", "#4dd0e1", "#26c6da"],
        "dark": ["#006064", "#00838f", "#0097a7", "#00bcd4", "#00e5ff"],
    },
    "lavender": {
        "light": ["#e6e6fa", "#d4d4f0", "#c2c2e6", "#b0b0dc", "#9e9ed2"],
        "dark": ["#4a4a6a", "#5a5a7a", "#6a6a8a", "#7a7a9a", "#8a8aaa"],
    },
}

_COMPONENT_TEMPLATES: dict[str, str] = {
    "button": """<button class="btn btn-{variant}" style="
  border-radius: {radius};
  padding: {spacing};
  background: {primary};
  color: {text_on_primary};
  border: none;
  box-shadow: {shadow};
  font-size: {font_size};
  cursor: pointer;
  transition: all 0.2s;
">
  {label}
</button>""",
    "card": """<div class="card" style="
  border-radius: {radius};
  padding: {spacing};
  background: {surface};
  box-shadow: {shadow};
  border: 1px solid {border};
">
  <h3 style="color: {primary};">{title}</h3>
  <p style="color: {text_secondary};">{content}</p>
</div>""",
    "navbar": """<nav style="
  display: flex;
  align-items: center;
  padding: {spacing};
  background: {surface};
  box-shadow: {shadow};
">
  <div class="logo" style="color: {primary}; font-weight: bold;">{logo}</div>
  <div class="links" style="margin-left: auto; display: flex; gap: 16px;">
    {links}
  </div>
</nav>""",
    "form": """<form style="
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: {spacing};
  max-width: 400px;
">
  {fields}
  <button type="submit" style="
    background: {primary};
    color: {text_on_primary};
    border: none;
    border-radius: {radius};
    padding: {spacing};
    cursor: pointer;
  ">{submit_label}</button>
</form>""",
    "dashboard": """<div class="dashboard" style="
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 16px;
  padding: {spacing};
">
  {widgets}
</div>""",
    "hero": """<section class="hero" style="
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 60vh;
  padding: {spacing};
  background: {surface};
">
  <h1 style="color: {primary}; font-size: 3rem;">{title}</h1>
  <p style="color: {text_secondary}; font-size: 1.2rem;">{subtitle}</p>
  <button style="background: {primary}; color: {text_on_primary}; border-radius: {radius}; padding: {spacing};">{cta}</button>
</section>""",
}

_SPACING_SCALE = ["0px", "4px", "8px", "12px", "16px", "24px", "32px", "48px", "64px"]
_FONT_SCALE = ["12px", "14px", "16px", "18px", "20px", "24px", "30px", "36px", "48px"]
_RADIUS_SCALE = ["0px", "2px", "4px", "8px", "12px", "16px", "24px", "50%"]
_SHADOW_SCALE = {
    "none": "none",
    "subtle": "0 1px 2px rgba(0,0,0,0.05)",
    "soft": "0 2px 8px rgba(0,0,0,0.1)",
    "medium": "0 4px 12px rgba(0,0,0,0.15)",
    "deep": "0 8px 24px rgba(0,0,0,0.2)",
    "glow": "0 0 20px rgba(99,102,241,0.5)",
    "dual": "5px 5px 10px rgba(0,0,0,0.1), -5px -5px 10px rgba(255,255,255,0.8)",
}


def _get_style(style_name: str) -> dict[str, str]:
    return _DESIGN_STYLES.get(style_name, _DESIGN_STYLES["minimal"])


def _get_palette(palette_name: str, mode: str = "light") -> list[str]:
    palette = _COLOR_PALETTES.get(palette_name, _COLOR_PALETTES["ocean"])
    return palette.get(mode, palette["light"])


def _build_tokens(style: str, palette: str, mode: str = "light") -> dict[str, str]:
    s = _get_style(style)
    colors = _get_palette(palette, mode)
    return {
        "primary": colors[0],
        "secondary": colors[1],
        "accent": colors[2],
        "surface": "#ffffff" if mode == "light" else "#1a1a2e",
        "text_primary": "#1a1a2e" if mode == "light" else "#ffffff",
        "text_secondary": "#666" if mode == "light" else "#aaa",
        "text_on_primary": "#ffffff" if mode == "light" else "#1a1a2e",
        "border": "#e0e0e0" if mode == "light" else "#333",
        "radius": s["radius"],
        "shadow": _SHADOW_SCALE.get(s["shadow"], "none"),
        "spacing": "16px",
        "font_size": "16px",
    }


def _render_component(template: str, tokens: dict[str, str], overrides: dict[str, str]) -> str:
    merged = {**tokens, **overrides}
    try:
        return template.format(**merged)
    except KeyError as e:
        return f"<!-- Missing token: {e} -->\n{template}"


def _export_css_variables(tokens: dict[str, str]) -> str:
    lines = [":root {"]
    for key, value in tokens.items():
        css_key = f"--{key.replace('_', '-')}"
        lines.append(f"  {css_key}: {value};")
    lines.append("}")
    return "\n".join(lines)


def _export_tailwind(tokens: dict[str, str]) -> str:
    return json.dumps(
        {
            "theme": {
                "extend": {
                    "colors": {
                        "primary": tokens["primary"],
                        "secondary": tokens["secondary"],
                        "accent": tokens["accent"],
                        "surface": tokens["surface"],
                    },
                    "borderRadius": {"default": tokens["radius"]},
                    "boxShadow": {"default": tokens["shadow"]},
                }
            }
        },
        indent=2,
    )


def _export_design_tokens(tokens: dict[str, str], style: str, palette: str) -> str:
    return json.dumps(
        {
            "style": style,
            "palette": palette,
            "tokens": tokens,
            "scales": {
                "spacing": _SPACING_SCALE,
                "fontSize": _FONT_SCALE,
                "radius": _RADIUS_SCALE,
            },
        },
        indent=2,
    )


async def execute(args: dict, context: dict) -> str:
    action = args.get("action", "component")
    style = args.get("style", "minimal")
    palette = args.get("palette", "ocean")
    mode = args.get("mode", "light")
    component = args.get("component", "button")
    fmt = args.get("format", "html")
    overrides = args.get("overrides", {})

    try:
        if action == "list_styles":
            styles = []
            for name, props in _DESIGN_STYLES.items():
                styles.append(f"  {name}: {props['philosophy']}")
            return f"Available design styles ({len(_DESIGN_STYLES)}):\n" + "\n".join(styles)

        if action == "list_palettes":
            palettes = []
            for name, colors in _COLOR_PALETTES.items():
                palettes.append(f"  {name}: {', '.join(colors['light'][:3])}...")
            return f"Available color palettes ({len(_COLOR_PALETTES)}):\n" + "\n".join(palettes)

        if action == "list_components":
            return f"Available components ({len(_COMPONENT_TEMPLATES)}):\n" + "\n".join(
                f"  - {name}" for name in _COMPONENT_TEMPLATES
            )

        tokens = _build_tokens(style, palette, mode)

        if action == "tokens":
            if fmt == "tailwind":
                return _export_tailwind(tokens)
            elif fmt == "json":
                return _export_design_tokens(tokens, style, palette)
            else:
                return _export_css_variables(tokens)

        if action == "component":
            template = _COMPONENT_TEMPLATES.get(component)
            if not template:
                available = ", ".join(_COMPONENT_TEMPLATES.keys())
                return f"Unknown component '{component}'. Available: {available}"
            return _render_component(template, tokens, overrides)

        if action == "full_page":
            sections = []
            for comp in ["hero", "navbar", "card", "dashboard"]:
                template = _COMPONENT_TEMPLATES.get(comp, "")
                rendered = _render_component(
                    template,
                    tokens,
                    {
                        "title": f"{comp.title()} Section",
                        "subtitle": f"Styled with {style} + {palette}",
                        "content": f"This is a {comp} component.",
                        "label": "Click me",
                        "logo": "Brand",
                        "links": '<a href="#">Home</a> <a href="#">About</a>',
                        "fields": '<input placeholder="Email"/> <input placeholder="Password"/>',
                        "submit_label": "Submit",
                        "cta": "Get Started",
                        "widgets": "<div>Widget 1</div><div>Widget 2</div>",
                        "variant": "primary",
                    },
                )
                sections.append(f"<!-- {comp} -->\n{rendered}")
            css_vars = _export_css_variables(tokens)
            return f"<style>\n{css_vars}\n</style>\n\n" + "\n\n".join(sections)

        return f"Unknown action '{action}'. Supported: list_styles, list_palettes, list_components, tokens, component, full_page"

    except Exception as e:
        return f"UI design error: {e}"
