from math import ceil


def plan(row, cause):
    if cause == "seam":
        return {"action": "reseal_seam", "station": "接缝台", "retest": "全开位置连续扫缝"}
    if cause == "gasket":
        return {"action": "check_lens_board_gasket", "station": "镜板台", "retest": "镜板压合后二次暗箱扫描"}
    patch_stock = {"coated_cloth": "哑黑柔性纤维补片", "leather": "薄柔皮基背衬"}
    if row["tear_mm"] > 6 or row["base"] not in patch_stock:
        return {"action": "hold_for_panel_rebuild", "station": "皮腔工位", "retest": "拆检折脊与邻褶"}
    return {"action": "prepare_pinhole_patch", "station": "柔性补片台",
            "patch_stock": patch_stock[row["base"]], "patch_length_mm": ceil(row["tear_mm"] + 6),
            "retest": "补片固化后各做一次折叠和拉出暗箱测试"}
