PROFILE = {
    "title": "桥镜修相·折叠相机皮腔漏光补片诊断",
    "direction": "跨台架稳定特征选择",
    "summary": "桥镜修相的 6 人维修台接收折叠相机。暗箱内相似的进光会被统记为漏光，新旧台架的读数漂移使备料靠师傅经验，反复采满六个测项会压缩拆机时间。本服务从拆机确认记录筛出可跨台架复用的指标，再向修补和复测台分派材料与补测。",
    "workflow": [
        "09:05 从暗箱导入 bellows_intake_day03.csv，确认器材号、皮腔基底与实际拆机标签。",
        "09:20 将 2 台暗箱作为独立验证组，仅用其余暗箱的互信息排名表筛选测项。",
        "09:30 QB-01 进入许可图样补片，核对折脊编号、补片长度和同架复测方式。",
        "09:35 QB-02 交接缝维护台，避免将连续缝隙按孤立针孔局部贴补。",
        "09:40 QB-03 让密封台查镜板垫片，皮腔暂时保留。",
        "09:45 QB-04 的基底无历史参照，交师傅人工检查；QB-05 补做缺失的暗箱测项。",
        "10:00 值班负责人审核分流单、封存训练分组和每台可节省的测项秒数。",
    ],
    "method": "在每台训练暗箱内计算候选测项和拆机根因间的互信息，按入选票数及平均排名选择在多台架稳定的测项，再以高斯朴素贝叶斯分类针孔、接缝、镜板垫片。分类先验按本批实测构成重新估计，而不是沿用历史的针孔偏多比例；整台暗箱留出比较既报告与多数类基线的差距，也校准自动开工门槛。候选记录按必测项、基底支持、读数范围、概率口径依次校验，人工复核与补测各自成表。",
    "fields": {
        "bench": "category", "base": "category", "crease_no": "number",
        "dark_dots": "optional_number", "seam_halo": "optional_number",
        "board_halo": "optional_number", "pressure_pct": "optional_number",
        "ambient_lux": "optional_number", "bellows_depth_cm": "optional_number",
        "tear_mm": "number", "confirmed_cause": "optional_category",
    },
    "options": {
        "confidence_floor": "自动开工所需最小分类概率，范围 0.5–0.999，默认 0.82；实际门槛另须通过本批留出校准。",
    },
}
