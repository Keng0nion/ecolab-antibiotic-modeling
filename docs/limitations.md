# Limitations and claim boundaries / 局限性与声明边界

适用版本：应用 `6.2.4` / 分析 `2.2.0` / 教学核心 `2.0.0` / 验证程序 `1.9.0`；原始数据保留。

## 当前可以支持的声明

- Learn / Sandbox 提供 L1 教学、模型探索及确定性运行清单。
- Research Workspace 实现真实数据 QC、训练拟合、整轨迹训练 CV、冻结后的开发比较、诊断、不确定性及敏感性分析。
- 工程流程可保存数据与设置、检查包完整性、在精确兼容版本显式复算；软件测试检查已声明的数学和交换契约。
- 能力按每次运行评估；L3 流程标签表示进行了校准与诊断，不自动证明收敛、识别或泛化。

## 当前不能支持的声明

- 临床决策、患者给药、治疗建议、临床 S/I/R 分类。
- 通用或条件匹配的 E. coli 实验预测器。
- 将 OD600 当作 CFU/mL，或通用 OD→CFU 换算。
- 使用当前无药数据拟合或验证五药的 `zMIC`、`kappa`、`psiMin`。
- 将已查看开发集当作未触碰测试或独立外部验证；形式无泄漏不等于实验独立。
- 将“计算完成”“测试通过”当作“优化收敛”“模型稳定”或“科学验证成功”。

## 验证范围声明（R07）

- 本仓库的 time-kill 真实数据验证**仅来自 Foerster et al. (2016)**（淋病奈瑟菌 *Neisseria gonorrhoeae*，23 个原始文件、9 种药物；`validation/datasets/foerster-2016-timekill-v1/`，数据来源 `sunnivas/PDfunction`，GPL-3.0）。
- **大肠杆菌（*E. coli*）time-kill 的真实数据验证尚未完成**；两阶段 Regoes 引擎、可选 Tobit 一阶段、区间覆盖率与参数恢复结论在大肠杆菌 time-kill 上**仅由模拟研究支持**，不能当作真实实验验证。
- R07 不引入新的大肠杆菌 time-kill 数据集，也不修改 Foerster 数据集 v1 的内容与校验和；既有 BW25113 OD600 数据同样未改写。
- 所有模拟（R06 的 21 600 数据集、R07 的区间宽度/机制/Tobit-lod/wild-bootstrap 原型）只检验数值与统计行为，不替代独立实验重复或同行评议。

## 教学动力学范围

单一均质种群、单药分段恒定浓度；正净增长使用密度约束 Logistic，非正增长在 log10 状态推进。模型不含耐药进化、持留或异质亚群、联合用药、人体药代动力学、空间扩散、生物膜、宿主免疫。

`zMIC` 是药效函数零净增长浓度，不是无限定普通 MIC。五药参数来自 CAB1/LB（环丙沙星 `κ` 另并入 Foerster 2016 的一致估计），迁移到 BW25113 目标；`K=10^9 CFU/mL` 是教学假设，不是测量。

## 数据与评价边界

内置 Figshare 子集只有 12 条 BW25113 无药、原始未扣空白 OD600 轨迹。`Cond00003` 不等于目标补充 M9；同管分孔及曲线标签不能证明独立生物实验批次。后四条原角色 `validation` 的曲线已在此前版本查看，当前明确为 `development_comparison`，不改写原始数据。

`OD=b+s(N/K)` 的干扰参数只在训练侧剖面化，不能标定绝对 CFU 或 K。新增直接 OD Logistic/Gompertz 是经验观察尺度曲线；形状 rate 与拐点 timing 不是原文 log-population 的比增长率 / 生理 lag。方法选择及差异见 [方法证据](./research-method-evidence.md)。

快速示例（`small` 预设，6.0.0/6.1.0 示例；当前 6.2.4 版本化示例为 `precision` 预设）训练 CV 选中均值基线，开发 macro RMSE `0.00304756 OD`；原潜在模型 `0.00833386 OD`，更差且未收敛。不能把基线的分数宣传为 Logistic/Gompertz 的改进，也不能依据有限未收敛搜索断言参数模型充分优化后仍较差。完整数值见 [作品集案例](./portfolio-case-study.md)。

## 不确定性、敏感性与可识别性

- Monte Carlo 独立三角工程范围产生探索性模拟区间，不是校准置信区间。
- Morris 用完整边界，Sobol 用拟合点附近独立分布；输入空间不同，不要求排名相同。小样本指数可负、可 `S1>ST`，保留原值与精度警告，不裁剪。
- Sobol 配对行 bootstrap 仅估计给定输入分布的采样误差，不涵盖模型或数据误差。
- 整训练轨迹 bootstrap 保留联合样本，但独立性未验证；其区间条件于冻结模型、边界和成功收敛重拟合，不包含选模不确定性，也不是新轨迹预测区间。
- 新增的整轨迹预测带使用独立留出的训练曲线做 split-conformal 校准：先按种子分割，再只在拟合组内选模和拟合；每条校准曲线以跨全部观测时间的最大绝对残差计分。覆盖率依赖独立曲线可交换及未来时间支持相似，这些条件尚未验证。
- 内置数据有 8 条训练曲线，40% 留作校准后只有 4 个校准单元；有限样本次序最多支持 80% 水平，90% 和 95% 明确不可用。该带对应校准组所拟合的模型，不使用全训练集重拟合结果。
- **本文件所有统计覆盖率数字均为 `DEVELOPMENT_ALREADY_VIEWED` 曲线上的诊断**：模拟部分是参数化自洽检验，真实数据部分均为池内随机拆分或明确标注的跨批/样本外对照；没有一个是未接触留出或外部验证。每个数字同时标注边际/条件、同批/跨批、池内/样本外。
- **边际覆盖率与条件覆盖率是两个量，不能互相替代。** 重复抽校准的模拟研究给出边际覆盖率 79.6%（80% 水平，区间含名义值）；真实曲线研究（312 条 Cond00003）给出 80.2% / 90.2% / 95.2%（80/90/95%）。这些说明实现在可交换前提下按名义工作。旧版报告引用的 73.08% 是**给定这一次半径**的条件覆盖率，4 个校准单元下服从 `Beta(4,1)`（均值 0.80，出现 ≤73.08% 的概率 28.5%），不是低覆盖的证据。条件覆盖率本身不集中：4 个单元时标准差 0.163、5% 分位 0.47，加到 19 个单元才降到 0.093 / 0.64。详见 [预测带覆盖率研究](./prediction-band-coverage.md)。
- **可交换范围远小于条件 ID 的范围。** 用内置 12 条算出的半径，在同批剩余 8 条上覆盖 81.3%，在同一条件、同一轮次的另外 300 条上只有 21.2%；对照组（从 312 条随机抽 4+4）达到 80.2%。因此 80% 带只对与校准曲线同批次的未来曲线成立，不能读作对该条件更广总体的覆盖率承诺。源数据没有孔位或板号，可交换边界只能用标签相邻性间接旁证（相邻编号的偏移差 0.00561，距离 32+ 为 0.00733），无法定位到具体平板。
- **短差来自曲线的选取，不是数量。** 同样 12 条曲线、同样 4+4 拆分、同样 80% 水平，只把内置的"连续 12 条"换成"按离散度分层 12 条"，对其他 287 条的覆盖率从 20.7% 升到 82.7%，半径从 0.0111 放宽到 0.0627。带因此变宽，但原来的窄是假象。
- **跨轮次不可迁移。** `Cond00007` 在三个轮次都有曲线：轮内覆盖 81.1%，跨轮次只有 51.0%；从最同质的轮次迁移出去最差（27.8–29.8%）。把校准池按轮次各取一半能回到 75.5%，但 4 个校准单元跨不过两轮差异，未完全达到名义值。任何分数变换都修不了分布偏移——要覆盖另一个轮次，只能用那个轮次的校准数据，或把轮次写进模型。
- **两三个轮次估不出轮间方差。** 轮数最多 3 时自由度只有 2，把轮次当随机效应去估方差分量不可靠；本轮不承诺"轮次随机效应"，只报告按轮次条件化（Mondrian）与 leave-one-round-out 的经验覆盖率。
- **分层选取的收益不迁移。** 冻结规则后，分层 12 条在池内覆盖 82.5%，在从未参与排序的 Round04 只有 51.0%，在 Round02 跨培养基面板是 0%。结果 I 把结果 F 的适用范围限定为"同批次、同分布"。
- **跨培养基同样不可迁移，而且扩大数据集会让它更差。** 在 Round02 的 24 个培养基 × 12 条曲线面板上，同条件校准覆盖 79.95%，换一个培养基只剩 24.53%，半径需放宽 4.63 倍。把 8 个条件池化只能回到 75.4% / 84.7% / 88.4%（80/90/95%），且把校准单元从 4 加到 19 仍停在 74–76%。因此"把内置数据集扩成跨培养基"会让单一培养基用户拿到的带从 79.95% 降到 75.4%：该扩的是同一总体内的异质性，不是不同总体。单个条件只有 12 条曲线，4 条用于拟合后最多剩 8 个校准单元，逐条件无法表达 90% / 95%。
- **同时带比逐点带宽 4 倍，且常数半径同时过宽与过窄。** 同一 80% 水平，整轨迹同时半径 0.0677，逐点半径均值 0.0167（4.5 h 处 0.0021，11 h 处 0.0574）。宽度差异来自"同时覆盖 44 个时间点"这一声明，不是数据。若只承诺逐点覆盖，应改声明并重算半径，不能混着说。用只依赖均值曲线的时间权重可以在保持同时声明的前提下把平均带宽再降 38%（0.1353 → 0.0843），同时覆盖 80.8% → 80.7%（基本不变），逐点覆盖由 88.3–99% 收到 94–99%；该变体未实施，因为带不再是常数半径，需改 schema 与回放契约并升分析版本。
- 真实留出曲线检验（12 个新条件 × 4 条曲线）得到 35/48 = 72.9% 覆盖（95% CI 59.0–83.4%）。该区间仍包含 80%，且每个条件只有 4 条留出曲线、各自半径不同，因此它既未证明达到 80%，也未证明低于 80%；见 [外部数据模型测试](./external-model-test.md)。
- `small` 的 20 次 bootstrap 尾部分辨率不足；选中无参数基线时参数区间为空是正确行为。
- `objectiveSlices` 固定其他生物参数并重新优化 OD 干扰参数，不是真 profile likelihood。秩亏 covariance 为 `null`；伪逆不能冒充已识别参数的不确定性。
- 杀菌工作流的组级 `unitGrowthRateIdentifiability` 是**条件**剖面：只让该浓度组的 ψ(C) 变化，N0 与残差尺度固定在菌株拟合值；它不是联合置信域。`identified` 只表示该组能定出自己那一档的净增长率，不证明 ψMax 可从该组识别。
- 加药后全部观测贴检测限的浓度组只给单侧 95% 剖面界，不给点估计；记录为精确值但恰好等于检测限的观测按“可能删失”再判一次，两次读数取较保守者。`modelWithinUnitSupport95` 取两次读数的并集，`true` 不代表拟合良好。
- Excel 导入只读取第一个工作表，公式取缓存值，Excel 日期序列不转换成日期，合并单元格、隐藏行与样式被忽略；转换结果必须通过同一个严格 CSV 导入器，列名、单位与测量语义不会被推断。工作簿里的第二个工作表不会被静默合并。转换层最多接受 100 000 行 × 256 列；“每孔一列”的宽表（例如原始 96 孔板布局）会被拒绝，需要先转成一行一个观测的长表。
- 共享拟合入口要求精确训练观测数至少为自由参数数加一，并另作局部 Jacobian 秩检查。数量门槛只是必要条件，不保证全局可识别；失败时不产生参数、预测、残差或验证数字。
- profile likelihood 以模型和似然假设为条件。OD 最小二乘使用同方差 Gaussian 残差并解析剖析误差尺度；杀菌模型用删失 Gaussian likelihood。任一主拟合或必要重拟合未收敛时，profile 状态为 `NOT_ASSESSED`，不能拿端点当作置信限。
- **R10 两阶段可识别性诊断是有限盒内的条件分类**：`analyze(..., diagnostics=True)` / CLI `--diagnostics` 的 `profile_diagnostics`、`identifiability`、`convergence_diagnostics` 条件于模型、默认参数盒与权重，使用 `F(1, n−4)` 阈值映射到 delta-NLL（不是 Raue 2009 常用的渐近 `χ²₁`）。`structural_non_identifiable` 只表示盒内两侧 profile 都未穿越阈值，是结构候选而非全局证明；`boundary_constrained` 表示点估计在盒边界；`fit_failed` 表示受限重拟合重试后仍失败；`not_identified` 汇总表示四参数中无 `identified`，可能由边界/实际不可识别/结构候选/拟合失败组成，必须看逐参数分类。边界参数（ψmin≈0、κ 大）的 `0.5χ²_0+0.5χ²_1` 混合阈值或 Feldman–Cousins 区间本轮未实现；OD 路径 `profile.py` 用 `lower/upper=None` 与 `openLower/openUpper`，两阶段用边界值加 `low_at_bound/high_at_bound` 与 `open_sides`，两者命名不可混用。`EXACT_FIT` 时 profile 分类为 `exact_fit`，不评估可识别性。
- **R16 边界单侧阈值与形状分类是 opt-in 的有限盒条件近似**：`analyze(..., boundary_intervals=True)` / CLI `--boundary-intervals` 的 `boundary_profile_intervals` 与 `boundary_thresholds` 仅在 `boundary_intervals=True` 且 `status == 'GRID_CONSISTENT'` 时写入；默认路径与仅 `diagnostics=True` 不新增顶层键，`diagnostics=True` 且 `boundary_intervals=False`（且 `hc3_intervals=False`）时 R10 三键既有键值不变。单侧阈值用有限样本 `F(1, n−4; 0.90)` 映射到 delta-NLL（n=21 时 `1.720211`，LR `3.440423`），是有限样本类比，不是 `0.5χ²_0 + 0.5χ²_1` 混合分布的精确校准；渐近参考 `χ²_{1,0.90}`（delta-NLL `1.352772`，LR `2.705543`）仅作对照。`boundary_status` 的 `at_bound` 为 log 距离 `< 1e-5`、`near_bound` 为 `≤ 0.5`（`_NEAR_BOUND_TOL = 0.5`，约 1.65 倍因子；`kappa_5` 因此多为 `near_bound` 而非内部）；`near_bound` 区间为近似且 `applicable=False`，`interior` 不适用（`low`/`high=None`）。`shape_class` 基于 R10 双侧 profile 阈值（n=21 时 `2.442016`），不是单侧阈值；`multi_root` 表示网格穿越 >2、局部极小、非单调细化或 continuation 缓存非单调，可能来自 profile continuation 的多模态或局部极小，不改变默认路径。真值恰在盒边界时单侧区间包含盒边界，条件覆盖恒为 1；真值在盒内但 MLE 触界时覆盖可能低于名义水平（模拟报告 Wilson 95% CI，不据小样本 pilot 声称已观察到的欠覆盖）。结论条件于模型、默认参数盒与权重，仅由 OLS、m=8、design 噪声、21 浓度的模拟支持，不外推到 WLS、adaptive-eb、其他 m、异方差、离群或删失。Feldman–Cousins 完整似然比排序、Kreutz PPL、多参数联合边界混合与 Monte Carlo 阈值校准未实现；`boundary_thresholds` 未写 `f_quantile`。
- **R10 数值守卫的适用范围**：极端权重尺度（如均匀方差 `1e12`/`1e300`）通过优化器权重归一化与尺度不变 `EXACT_FIT` 判定恢复正确状态；极端混合方差（跨 600 个数量级）不再抛异常但仍是数值病态输入，可能贴边界并伴随少量 RuntimeWarning，不能据此声称正常精度。`_algebraic_starts` 的 `g=(1-q)+rho*q` 与 `predict` 的 `(1-q)-rho*q` 符号不一致是已知起点启发式缺陷，因修复会改变默认浮点路径，本轮为逐字节不变未改；最终拟合用 `predict` 评估 SSE，现有结果不受影响。
- 端点必须用求根解到阈值，不能直接读网格插值：五点网格会把 `psiMax` 的 IID 区间低估约 10 倍（`±0.345%` 对 `±3.66%`）。`precision` 预设的 AR(1)+随机截距块是锚定在 IID 估计上的敏感性区间，nuisance 仍按 IID 最小二乘重优化，不是联合 AR(1) 重拟合；两端不对称，不能当标准误。其 `lambda` 只由 8 条曲线估出，抽样不确定性未传播；`psiMax` 的 AR(1) 上端比 IID 上端更靠近估计点，属于锚定近似的副作用，不得引用为更紧的上界。
- 杀菌分析的 `psiMin` 允许范围为 `[-5, -0.0001]` log10/h；浓度组 ψ(C) 扫描范围为 `[-5, 2]` log10/h。命中下界会逐项报告；当 profile 支持在下界仍开放时，点估计为空，只提供有数据支持的单侧界。
- Table S1/S2 回归夹具只保留四个参数的模型标准误均为正、有限且小于对应估计绝对值的表格行；其余极弱或舍入不确定的行和重复的 DG666 行均有理由记录。该夹具检查抄录、单位与方程数值，不重拟合原始 CFU 轨迹，也不证明原论文模型可在当前条件下复现。
- 注册表中从 CAB1/LB 迁移的教学校准组机器标记为 `teaching_calibration_only`，不具备研究条件匹配资格；把该标记改掉需要真正的条件匹配验证。
- 整体 `completed=true` 可以同时有 `converged=false`、`identified=false`、`precisionAssessed=false`。

## 存储、回放与工程限制

- 本地计算与数据不上传分析服务器，但首次静态资源加载仍访问部署站点；本地存储不等于云备份。
- IndexedDB 初始化不可用时降级为易失内存；运行时配额失败显式报错。清除站点数据会删除保存记录，必须自行保留导出备份。
- IndexedDB 列表仍读取完整记录，长期大数据量的分页与配额管理尚未优化。
- 研究包最多 32 MiB，含完整数据/输入但依赖精确内置软件；不是独立可执行文件，也不承诺无限跨版本复算。缺输入的旧包只查看。
- 导入检查不自动运行；`replayable` 只表示可尝试，复算同时比较科学投影与完整 manifest 才确定 matched。哈希不证明来源身份、数据真实或结论有效。
- 回放预览只在内存，不关联或覆盖当前数据集分析，不会自动持久化。
- Sandbox JSON 仍是运行清单，不是项目导入包；防公式注入 CSV 不承诺任意字符串无损往返。

## 尚未完成的验证

- Chromium 隔离自动化检查不等于完整 Chrome/Firefox/Safari 人工、键盘或读屏可访问性矩阵；Safari WebDriver 仍需启用 Allow remote automation。
- 未测量浏览器交互、启动或网络性能 P95；静态字节预算审计不是延迟测试。单次 smoke 耗时不代表 P95。
- 自动化测试不能替代同行评议、实验重复、充分优化预算、统计精度或独立验证。
- R08 已合并到 `main`（PR #1，merge commit `1221907`）并推送 GitHub；`.github/workflows/deploy-pages.yml` 在 push 到 `main` 后运行 `npm run build:public` 并发布 `dist/web/`（2026-12-24T18:43:04Z 触发的 Deploy Ecolab to GitHub Pages 已 success）。R08 本地验证状态见 [R08 优化记录](./archive/rounds/R08-optimization.md) §七；发布检查表见 [发布检查表](./release-checklist.md)。

## English summary

This is a teaching and research-exploration tool, not clinical decision support or a condition-matched experimental predictor. Drug parameters are transferred from CAB1/LB; admitted data are untreated raw OD600 in Cond00003, not absolute CFU. Previously viewed holdout curves are development comparisons with unverified experimental independence.

The quick example selects the training-mean baseline; parameterized fits remain nonconverged. The new-trajectory OD band uses a separate training-only fit/calibration split; with four calibration trajectories, only an 80% finite-sample level is resolvable. The band corresponds to the model fitted on the calibration branch, not the full-training-set refit. Marginal coverage and conditional coverage are different quantities: repeated-calibration studies reach nominal (79.6% simulated, 80.2% / 90.2% / 95.2% on 312 real curves), while the 73.08% quoted earlier is the conditional coverage of one realised radius, which follows Beta(4, 1) and is not evidence of under-coverage. Conditional coverage never concentrates at a finite calibration count. The exchangeability scope is far narrower than the condition ID: the bundled twelve cover 81.3% of their own block but 21.2% of the other 300 curves of the same condition and round, and a band calibrated in one round covers 51.0% of another round. Nor do conditions transfer: on a 24-medium panel from Round02, same-medium calibration reaches 79.95% while a different medium drops to 24.53% and would need a 4.63x wider radius; pooling eight media recovers only 75.4% / 84.7% / 88.4%, and raising the calibration count from 4 to 19 leaves it flat at 74-76%. Widening the bundled dataset across media would therefore take a single-medium user from 79.95% to 75.4%. The shortfall tracks the heterogeneity of the calibration pool, not its size: the same twelve curves chosen by stratification instead of as a contiguous run cover 82.7% of the other curves (from 20.7%) at a 5.6x wider radius (0.0111 to 0.0627). A simultaneous band is also four times wider than a pointwise band at the same nominal level, which is the cost of the whole-trajectory claim rather than of the data. Completion, convergence, identification and precision are distinct. Engineering Monte Carlo ranges, paired-row Sobol uncertainty and conditional joint-trajectory bootstrap have different meanings; none establishes general model stability or antibiotic-effect validation.

Validation scope (R07): the only real time-kill data validation in this repository comes from Foerster et al. (2016), Neisseria gonorrhoeae, 23 files / 9 drugs (GPL-3.0 data). Real E. coli time-kill validation has not been done; conclusions for E. coli time-kill are supported only by simulation. No new E. coli time-kill dataset is introduced in R07. Local persistence is not backup. Replay requires exact built-in software and compares scientific output plus the full manifest; hashes do not authenticate sources. Browser automation and static-size audits do not establish a manual cross-browser/accessibility matrix, P95 performance or experimental validity. R16 adds opt-in one-sided boundary profile intervals and profile shape classes; the finite-sample F(1, n−4; 0.90) one-sided threshold is an analogue, not an exact 0.5χ²_0 + 0.5χ²_1 calibration, and simulation evidence is limited to OLS, m=8, design noise and 21 concentrations.
