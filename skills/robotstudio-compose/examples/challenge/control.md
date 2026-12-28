领域：control
验收 present：输入 Present 在周期2采样值=真。
验收 load：输入 Mass 在周期3采样值=2.8。
验收 route：任务 Weigh 第1次判断在周期3读取 Mass 为真走 then。
验收 gate：轴 Ram 在[0.40,0.55]秒内到达 0.06±0.0001米。
验收 heavy：输出 Heavy 上升沿=1次。
验收 due：输出 Heavy 首次置位≤0.60秒。
验收 light：输出 Light 上升沿=0次。
验收 home：轴 Ram 末位=0±0.0001米。
验收 done：输出 Complete 末态为真。
验收 cycle：总时长≤1秒。
人工复核称台标定记录。
