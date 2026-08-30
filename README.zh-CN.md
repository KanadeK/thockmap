# ThockMap

[English](README.md)

**把受控的逐键录音映射回实体键盘，离线找出相对声学异常键。**

ThockMap 是面向机械键盘装配与调校的命令行工具。它读取按指定键序录制的 16-bit PCM WAV，测量每次独立敲击，输出键盘形状的 SVG/HTML 热图以及 JSON、CSV 数据；第二条命令可把两次同布局录音按组内中位数归一后做改装前后对比。

它**不是**绝对“thock 分数”、轴体识别器或硬件故障诊断器，也不能让不同房间、麦克风、位置、增益或敲击方式下的录音变得可比。结果是测量与相对偏差，最终解释仍由使用者完成。

## 五分钟可复现实例

```powershell
uv sync --locked
uv run python examples/generate_demo.py --output demo-data
uv run thockmap analyze demo-data/baseline.wav --layout demo-data/layout.json --output demo-baseline
uv run thockmap analyze demo-data/candidate.wav --layout demo-data/layout.json --output demo-candidate
uv run thockmap compare demo-baseline/report.json demo-candidate/report.json --output demo-comparison
```

打开 `demo-comparison/comparison.html`，可看到合成候选录音中被故意削弱、缩短衰减的 `R` 键。生成器完全确定，适合同时验证分析、对比和报告链路。

分析自己的录音：

```powershell
uv run thockmap analyze recording.wav --layout layout.json --output report
uv run thockmap compare before/report.json after/report.json --output comparison
```

输出目录必须尚不存在。分析输出 `report.json`、`metrics.csv`、`heatmap.svg`、`report.html`；对比输出相应的 `comparison.*` 四个文件。捕获或输入失败时不创建输出目录。

## 录音协议

1. 固定键盘和麦克风，并记录房间、设备、增益、距离和敲击方式。
2. 录制未压缩的 16-bit 整数 PCM WAV，单声道或双声道，采样率至少 8 kHz。
3. 开头保留至少 500 ms 的真实环境静音，供工具估计底噪。
4. 严格按布局 JSON 的 `capture_order`，每个键只按一次；这是逐键测试，不是自然打字。
5. 每次敲击之间留出清晰安静间隔；不要裁掉开头静音、对旧录音降噪或修补缺失敲击。
6. 做前后对比时，必须保持房间、麦克风位置、设备增益、键盘位置、敲击方式和布局文件一致。

布局由 `name`、包含每个键 id 恰好一次的 `capture_order`，以及带 `id/label/x/y/w/h/group` 的 `keys` 构成。`group` 决定某键与哪些同类键取中位数比较；不要让大键和普通字母键无意中共用参考组。完整 JSON 示例见 [layouts/demo-pad.json](layouts/demo-pad.json)。

## 测量方法与边界

ThockMap 用 10 ms 能量包络、底噪相对阈值、滞回和最小敲击间隔检测 onset；随后测量峰值 dBFS、早期 RMS、频谱质心、主频，以及能观察到时的 20 dB 衰减时间。每个指标再与该键所属组的中位数比较。热图颜色表示偏离程度，不表示好坏。

前后对比使用“候选组内偏差减去基线组内偏差”。这能减弱整体录音增益差异，但不能消除环境变化，也不能证明某项改装造成了变化。自然打字、实时录音、自动识别键位、轴体分类、压缩音频、降噪和跨设备排名均不属于 v0.1。

## 失败与修复

| 错误 | 修复 |
| --- | --- |
| 静音或敲击太弱 | 确认录音设备确实收到键盘声音，保留开头静音并以可用电平重录 |
| 开头底噪过高 | 降低环境噪声、靠近麦克风或调整增益后重录；不要给旧录音降噪 |
| 削波 | 降低输入增益或拉远麦克风后重录；归一化无法恢复已丢失的波形 |
| 敲击数量不符 | 按 `capture_order` 每键一次、放慢速度并拉开间隔，同时排除碰桌声 |
| 布局无效 | 修正 JSON、重复 id、漏列键、非有限坐标或非正尺寸 |
| 报告不兼容 | 用完全相同的布局文件重新分析两次录音，不要手改报告强行兼容 |
| 输出已存在 | 选择新目录，或先自行归档旧报告；工具不会覆盖或合并 |
| WAV 不支持 | 导出至少 8 kHz 的未压缩 16-bit PCM 单/双声道 WAV |

预期边界错误向 stderr 输出一条 `error:` 并返回 1；命令语法错误返回 2；内部编程错误不会被吞掉。

## 本地验收、隐私与许可证

```powershell
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
```

该入口会运行格式、lint、严格类型、测试与分支覆盖率门槛，构建 wheel/sdist，生成并分析 demo，最后在全新虚拟环境安装 wheel 再调用已安装 CLI。

所有音频处理均在本地完成；ThockMap 不发起网络请求、不执行 shell、不动态加载代码，生成的 HTML 也不含脚本。报告不复制源 WAV，但会包含布局标签和派生测量，分享前请自行检查。

布局字段若看起来像表格公式，CSV 导出会仅在该单元格前添加英文单引号，防止表格软件把它执行为公式；JSON 仍保留原值并作为权威数据。

MIT 许可证。贡献规则见 [CONTRIBUTING.md](CONTRIBUTING.md)，安全报告方式见 [SECURITY.md](SECURITY.md)。
