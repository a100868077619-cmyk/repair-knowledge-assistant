from PIL import Image, ImageDraw, ImageFont


WIDTH = 1440
HEIGHT = 960
OUT_1 = "/home/hj/projects/repair-knowledge-assistant/reports/design-mockups/concept-1-manual-tokens.png"
OUT_3 = "/home/hj/projects/repair-knowledge-assistant/reports/design-mockups/concept-3-archive-home.png"


def font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    bold_candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    paths = bold_candidates if bold else candidates
    for path in paths:
      try:
          return ImageFont.truetype(path, size=size)
      except OSError:
          continue
    return ImageFont.load_default()


def rr(draw, xy, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def text(draw, xy, value, size, fill, bold=False, spacing=0):
    draw.text(xy, value, font=font(size, bold=bold), fill=fill, spacing=spacing)


def render_concept_1():
    img = Image.new("RGB", (WIDTH, HEIGHT), "#F4F2EC")
    draw = ImageDraw.Draw(img)

    rr(draw, (42, 42, 902, 918), 28, "#FBFAF6", "#D7D4CC")
    rr(draw, (928, 42, 1398, 462), 28, "#FBFAF6", "#D7D4CC")
    rr(draw, (928, 486, 1398, 918), 28, "#FBFAF6", "#D7D4CC")

    text(draw, (82, 78), "CONCEPT 01 / MANUAL MODE", 14, "#315E72", bold=True)
    text(draw, (82, 128), "维修手册型", 58, "#1F252B", bold=True)
    text(draw, (82, 196), "证据检索界面", 58, "#1F252B", bold=True)
    text(draw, (82, 268), "让技师第一眼看到页码、来源、风险提示和整本手册入口，", 22, "#5E6A73")
    text(draw, (82, 302), "而不是聊天气泡和泛化摘要。", 22, "#5E6A73")

    swatches = [
        (82, "#315E72", "工业蓝", "主按钮 / 页签 / 可信操作"),
        (332, "#C7682D", "警示橙", "关键注意事项 / 风险步骤"),
        (582, "#4E6B57", "工序绿", "已验证 / 可继续操作"),
    ]
    for x, color, title, subtitle in swatches:
        rr(draw, (x, 348, x + 230, 518), 22, "#FFFFFF", "#D7D4CC")
        rr(draw, (x, 348, x + 230, 444), 22, color)
        text(draw, (x + 18, 418), color.replace("#", "#"), 20, "#FFFFFF", bold=True)
        text(draw, (x + 18, 470), title, 22, "#1F252B", bold=True)
        text(draw, (x + 18, 500), subtitle, 15, "#5E6A73")

    rr(draw, (82, 540, 864, 860), 26, "#F9F7F1", "#D7D4CC")
    rr(draw, (82, 540, 864, 612), 26, "#EFE9DC")
    text(draw, (110, 566), "Repair Knowledge", 28, "#1F252B", bold=True)
    text(draw, (110, 598), "EVIDENCE FIRST INTERFACE", 12, "#5E6A73")
    rr(draw, (604, 560, 700, 592), 16, "#FFFFFF", "#D7D4CC")
    rr(draw, (714, 560, 810, 592), 16, "#FFFFFF", "#D7D4CC")
    text(draw, (622, 570), "比亚迪·秦", 13, "#5E6A73")
    text(draw, (742, 570), "防盗系统", 13, "#5E6A73")

    rr(draw, (102, 632, 432, 820), 22, "#FBFAF6", "#D7D4CC")
    rr(draw, (122, 652, 412, 800), 18, "#FFFFFF", "#BFD0D8")
    rr(draw, (300, 664, 396, 690), 13, "#EDF3F6")
    text(draw, (312, 672), "第 148 页 / 扭矩规格", 12, "#315E72", bold=True)
    for i in range(4):
        y = 710 + i * 28
        draw.line((142, y, 388, y), fill="#E6E1D6", width=1)

    rr(draw, (452, 632, 824, 820), 22, "#FBFAF6", "#D7D4CC")
    text(draw, (478, 668), "C113486 查询结果", 32, "#1F252B", bold=True)
    text(draw, (478, 708), "优先呈现原始证据页、页码上下文和整本手册入口。", 17, "#5E6A73")
    status_rows = [
        ("证据完整", "原文 + 页图 + 手册入口", "#4E6B57", "PASS"),
        ("高风险步骤", "断电前确认低压蓄电池状态", "#C7682D", "WARN"),
        ("缺证据时拒答", "不展示弱相关页面", "#A54436", "STRICT"),
    ]
    for idx, (label, subtitle, badge, badge_text) in enumerate(status_rows):
        y0 = 740 + idx * 44
        rr(draw, (478, y0, 798, y0 + 32), 16, "#FFFFFF", "#D7D4CC")
        text(draw, (494, y0 + 8), label, 15, "#1F252B", bold=True)
        text(draw, (586, y0 + 8), subtitle, 14, "#5E6A73")
        rr(draw, (742, y0 + 6, 790, y0 + 26), 10, badge)
        text(draw, (751, y0 + 10), badge_text, 11, "#FFFFFF", bold=True)

    text(draw, (968, 78), "TYPOGRAPHY", 14, "#315E72", bold=True)
    rr(draw, (968, 118, 1358, 240), 20, "#FFFFFF", "#D7D4CC")
    text(draw, (992, 156), "Noto Sans SC + IBM Plex Mono", 32, "#1F252B", bold=True)
    text(draw, (992, 198), "标题稳定、正文清楚，故障码和扭矩值用等宽字。", 17, "#5E6A73")
    rr(draw, (968, 260, 1358, 408), 20, "#FFFFFF", "#D7D4CC")
    text(draw, (992, 304), "C113486 / B1FCD17 / 5.25 L", 28, "#1F252B", bold=True)
    text(draw, (992, 354), "ECU-A17 · Page 148 · Torque 32 N·m", 26, "#315E72", bold=True)

    text(draw, (968, 524), "COMPONENT LANGUAGE", 14, "#315E72", bold=True)
    items = [
        ("证据卡", "纸张感卡片、页码角标、整本手册按钮固定在首屏。"),
        ("风险条", "橙色用于“注意事项”，红色只用于阻断和高风险。"),
        ("筛选器", "品牌、年份、系统保持低对比，不抢走证据内容。"),
    ]
    for i, (title, body) in enumerate(items):
        y = 562 + i * 112
        rr(draw, (968, y, 1358, y + 96), 20, "#FFFFFF", "#D7D4CC")
        text(draw, (992, y + 26), title, 24, "#1F252B", bold=True)
        text(draw, (992, y + 58), body, 16, "#5E6A73")

    img.save(OUT_1)


def render_concept_3():
    img = Image.new("RGB", (WIDTH, HEIGHT), "#F1EFE8")
    draw = ImageDraw.Draw(img)

    rr(draw, (34, 34, 1406, 926), 34, "#FCFBF7", "#CFC6B8")
    rr(draw, (34, 34, 1406, 122), 34, "#F7F5EF", "#CFC6B8")
    for y in range(66, 386, 32):
        draw.line((34, y, 1406, y), fill="#D8DEE4", width=1)

    text(draw, (70, 66), "Repair Knowledge Archive", 30, "#2A241F", bold=True)
    text(draw, (70, 98), "EVIDENCE INDEX FOR MECHANICS", 12, "#6F675D")
    nav = ["查询首页", "系统索引", "资料档案", "上传"]
    x = 1020
    for item in nav:
        w = 88 if item != "上传" else 58
        rr(draw, (x, 56, x + w, 90), 17, "#FFFFFF", "#CFC6B8")
        text(draw, (x + 18, 67), item, 13, "#6F675D")
        x += w + 10

    text(draw, (72, 172), "CONCEPT 03 / ARCHIVE HOME", 14, "#506B5D", bold=True)
    text(draw, (72, 238), "像技术档案馆一样", 72, "#2A241F", bold=True)
    text(draw, (72, 314), "组织维修证据", 72, "#2A241F", bold=True)
    text(draw, (72, 384), "首页不是聊天框，而是可检索的维修资料入口。先看查询范围、真实样例、", 22, "#6F675D")
    text(draw, (72, 418), "档案编号、页码来源和整本手册入口，再决定要不要展开证据细节。", 22, "#6F675D")

    rr(draw, (72, 454, 772, 616), 28, "#FFFFFF", "#CFC6B8")
    rr(draw, (92, 474, 600, 528), 18, "#FCFBF7", "#CFC6B8")
    rr(draw, (614, 474, 752, 528), 18, "#506B5D")
    text(draw, (114, 490), "2018年比亚迪秦 防盗系统 ECU端子图", 22, "#6F675D")
    text(draw, (647, 490), "检索证据", 20, "#FFFFFF", bold=True)

    filters = [("品牌: 比亚迪", 96), ("车型: 秦", 84), ("年份: 2018", 96), ("系统: 防盗系统", 112)]
    x = 92
    for label, w in filters:
        rr(draw, (x, 546, x + w, 580), 17, "#F1EFE8", "#CFC6B8")
        text(draw, (x + 14, 556), label, 13, "#6F675D")
        x += w + 10

    quick = [("C113486", 88), ("起动型铁电池", 116), ("窗控系统", 98), ("AION Y 识别信息", 150)]
    x = 92
    for label, w in quick:
        rr(draw, (x, 590, x + w, 622), 12, "#E9D8C8")
        text(draw, (x + 16, 600), label, 13, "#8A5A34", bold=True)
        x += w + 10

    rr(draw, (822, 154, 1370, 470), 28, "#FFFFFF", "#CFC6B8")
    text(draw, (850, 188), "当前档案命中", 22, "#2A241F", bold=True)
    rr(draw, (1236, 172, 1338, 196), 12, "#E2EAF1")
    text(draw, (1252, 178), "PAGE FIRST", 11, "#516D86", bold=True)
    rr(draw, (850, 214, 1342, 440), 22, "#FAF8F1", "#B9C6C0")
    rr(draw, (870, 230, 1002, 254), 12, "#DFE9E3")
    text(draw, (886, 236), "档案编号 RK-2026-148", 12, "#506B5D", bold=True)
    for i in range(4):
        y = 292 + i * 32
        draw.line((890, y, 1308, y), fill="#E6E1D6", width=1)
    draw.rectangle((1180, 276, 1194, 404), fill="#D9E2EA")

    rr(draw, (822, 492, 1370, 690), 28, "#FFFFFF", "#CFC6B8")
    text(draw, (850, 530), "比亚迪秦防盗系统", 36, "#2A241F", bold=True)
    text(draw, (850, 574), "ECU 端子图", 36, "#2A241F", bold=True)
    text(draw, (850, 620), "结果首屏直接展示原文页、资料来源、页码区间和整本手册入口。", 18, "#6F675D")
    text(draw, (850, 648), "摘要退后，只承担“帮你快读”的职责，不盖过原始证据。", 18, "#6F675D")

    bottoms = [
        (72, "#FFFFFF", "#CFC6B8", "#2A241F", "档案化标签", "用档案编号、页签、资料时间戳、系统索引，强化“资料库”而不是“聊天产品”的心智。"),
        (514, "#FFFFFF", "#CFC6B8", "#2A241F", "蓝图式背景", "非常淡的工程线框和结构网格，只提供行业氛围，不压过正文和证据截图。"),
        (956, "#FAEEEE", "#D4AAA3", "#9E4438", "证据门槛", "当核心实体未命中时，界面应展示“未找到精准资料”，而不是给出高分但不可靠的弱相关页面。"),
    ]
    for x, fill, border, title_fill, title, body in bottoms:
        rr(draw, (x, 666, x + 410, 872), 24, fill, border)
        text(draw, (x + 26, 706), title, 24, title_fill, bold=True)
        text(draw, (x + 26, 746), body, 17, "#6F675D")

    img.save(OUT_3)


if __name__ == "__main__":
    render_concept_1()
    render_concept_3()
