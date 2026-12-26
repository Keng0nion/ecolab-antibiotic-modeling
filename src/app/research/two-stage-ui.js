const $=id=>document.getElementById(id);
const EN = window.ECOLAB_LANG === 'en' || new URLSearchParams(location.search).get('lang') === 'en';
const EN_MAP = {
  'SE(${k}) / 稳健 SE': 'SE(${k}) / Robust SE',
  'HC3 因子 q(${k}) / mHK 因子（原 HKSJ 键）': 'HC3 factor q(${k}) / mHK factor (legacy HKSJ key)',
  'Jacobian 秩 / 条件数': 'Jacobian rank / condition number',
  'KKT 违背量': 'KKT violation',
  '加权 R² / 调整 R²': 'Weighted R² / adjusted R²',
  '残差标准误': 'Residual standard error',
  '有效样本量 / 权重比': 'Effective sample size / weight ratio',
  '纯误差失拟检验': 'Pure-error lack-of-fit test',
  "不可评估（${lof.reason??'—'}）": "Not assessable (${lof.reason??'—'})",
  '影响诊断（留一组）': 'Influence diagnostics (leave-one-group-out)',
  '标记组=': 'Flagged groups=',
  '无': 'none',
  '异质性 Q / p': 'Heterogeneity Q / p',
  '方差趋势 ρ(log c, log s²) / p': 'Variance trend ρ(log c, log s²) / p',
  '一阶段诊断（中位 lag-1 / DW / HC3 比）': 'Stage-one diagnostics (median lag-1 / DW / HC3 ratio)',
  '曲率标记组数 / 重复最小值组数': 'Curvature-flagged groups / repeated-minimum groups',
  '同时区间阈值（Bonferroni / Scheffé）': 'Simultaneous interval thresholds (Bonferroni / Scheffé)',
  '参数盒限制提示': 'Parameter-box constraint',
  '估计值受参数盒限制，区间可能偏窄/偏宽（': 'Estimate constrained by parameter box; interval may be too narrow or too wide (',
  '先验自由度 d0': 'Prior df d0',
  '先验方差 s0²': 'Prior variance s0²',
  '∞（方差齐性，合并）': '∞ (homoscedastic, pooled)',
  '稳健 EB 触发': 'Robust EB triggered',
  '是（存在离群方差）': 'Yes (outlier variance present)',
  '否（退化为 R04 超参数）': 'No (reduces to R04 hyperparameter)',
  '指标': 'Metric',
  '结果': 'Result',
  '状态': 'Status',
  '方法': 'Method',
  '单位': 'Units',
  '收缩系数': 'Shrinkage',
  '残差自由度': 'Residual df',
  'ΔNLL 阈值': 'ΔNLL threshold',
  '重启次数': 'Restarts',
  '初始 SSE': 'Initial SSE',
  '最终 SSE': 'Final SSE',
  '限制': 'Limitations',
  '${k} 95% 轮廓区间': '${k} 95% profile interval',
  '${k} 稳健区间（mHK 灵敏度）': '${k} robust interval (mHK sensitivity)',
  '${k} 同时区间（Scheffé, 4 参数）': '${k} simultaneous interval (Scheffé, 4 parameters)',
  '组': 'Group',
  '浓度': 'Concentration',
  '斜率': 'Slope',
  '方差': 'Variance',
  '权重': 'Weight',
  '自由度': 'df',
  '先验自由度(组)': 'Prior df (group)',
  '离群概率': 'Outlier probability',
  'HC3 比': 'HC3 ratio',
  '重复最小': 'Repeated min',
  '是': 'Yes',
  '否': 'No',
  '诊断项': 'Diagnostic',
  '参数值': 'Parameter value',
  '网格兼容': 'Grid compatible',
  '轮次': 'Cycle',
  '不一致点': 'Violations',
  '失败点': 'Failed points',
  '正在计算…': 'Computing…',
  '请选择不超过480 KiB的 CSV': 'Please select a CSV no larger than 480 KiB',
  '计算失败': 'Computation failed',
  'EcoLab 6.2.2 本地服务已连接': 'EcoLab 6.2.2 local service connected',
  '静态网页无法运行 Python。请在项目根目录执行 npm run build:web，再执行 python -m validation.local_research_server，打开 http://127.0.0.1:4173/。': 'The static page cannot run Python. From the project root, run npm run build:web, then python -m validation.local_research_server, and open http://127.0.0.1:4173/.'
};
const EN_SUBSTRINGS = {
  ' 95% 轮廓区间': ' 95% profile interval',
  ' 稳健区间（mHK 灵敏度）': ' robust interval (mHK sensitivity)',
  ' 同时区间（Scheffé, 4 参数）': ' simultaneous interval (Scheffé, 4 parameters)',
  ' / 稳健 SE': ' / Robust SE',
  'HC3 因子 q(': 'HC3 factor q(',
  ' / mHK 因子（原 HKSJ 键）': ' / mHK factor (legacy HKSJ key)'
};
const t=s=>{
  if(!EN) return s;
  if(EN_MAP[s] !== undefined) return EN_MAP[s];
  let out=String(s);
  for(const [zh,en] of Object.entries(EN_SUBSTRINGS)) out=out.split(zh).join(en);
  out=out.replace(/不可评估（([^）]*)）/, 'Not assessable ($1)');
  return out;
};
let result=null;
const fmt=v=>typeof v==='number'?(Number.isFinite(v)?Number(v.toPrecision(8)).toString():'—'):v===null||v===undefined?'—':String(v);
function table(target,headers,rows){const t=document.createElement('table');for(const row of [headers,...rows]){const tr=t.insertRow();for(const value of row){const cell=document.createElement(row===headers?'th':'td');cell.textContent=fmt(value);tr.append(cell);}}target.append(t);}
function clear(){result=null;$('save').disabled=true;$('result').hidden=true;for(const id of ['summary','groups','profiles','cycles','diagnostics'])$(id).replaceChildren();}
function intervalText(r,k,key='profile_intervals'){const iv=r[key]?.[k];if(!iv)return '—';const lo=fmt(iv.low)+(iv.low_at_bound?' (bound)':'');const hi=fmt(iv.high)+(iv.high_at_bound?' (bound)':'');return `${lo} – ${hi}`;}
function diagnosticRows(r){const rows=[];const inf=r.inference??{};const diag=r.diagnostics??{};const het=r.heterogeneity??{};const s1=r.stage_one_diagnostics??{};
  if(inf.standard_errors)for(const [k,v] of Object.entries(inf.standard_errors))rows.push([t(`SE(${k}) / 稳健 SE`), `${fmt(v)} / ${fmt(inf.robust_standard_errors?.[k])}`]);
  if(inf.hc3_factors)for(const [k,v] of Object.entries(inf.hc3_factors))rows.push([t(`HC3 因子 q(${k}) / mHK 因子（原 HKSJ 键）`), `${fmt(v)} / ${fmt(inf.mhk_factor??inf.hksj_factor)}`]);
  rows.push([t('Jacobian 秩 / 条件数'), `${fmt(inf.jacobian_rank)} / ${fmt(inf.jacobian_condition_number)}`],[t('KKT 违背量'), inf.kkt_violation]);
  rows.push([t('加权 R² / 调整 R²'), `${fmt(diag.r_squared)} / ${fmt(diag.adjusted_r_squared)}`],[t('残差标准误'), diag.residual_standard_error],[t('AIC / AICc / BIC'), `${fmt(diag.aic)} / ${fmt(diag.aicc)} / ${fmt(diag.bic)}`],[t('有效样本量 / 权重比'), `${fmt(diag.effective_sample_size)} / ${fmt(diag.weight_ratio)}`]);
  const lof=diag.lack_of_fit??{};rows.push([t('纯误差失拟检验'), lof.status==='assessed'?`F=${fmt(lof.f_statistic)}, p=${fmt(lof.p_value)}`:t(`不可评估（${lof.reason??'—'}）`)]);
  const infl=diag.influence??{};rows.push([t('影响诊断（留一组）'), `${infl.status}; max Cook=${fmt(infl.max_cooks_distance)}; max |DFBETAS|=${fmt(infl.max_abs_dfb)}; ${t('标记组=')}${(infl.flagged??[]).map(f=>f.group??f.index).join(', ')||t('无')}`]);
  if(het.q_statistic!==undefined)rows.push([t('异质性 Q / p'), `${fmt(het.q_statistic)} / ${fmt(het.p_value)}`],[t('I² / τ²(DL) / τ²(REML)'), `${fmt(het.i_squared)} / ${fmt(het.tau2_dl)} / ${fmt(het.tau2_reml)}`]);
  const vt=diag.variance_trend??{};if(vt.log_concentration)rows.push([t('方差趋势 ρ(log c, log s²) / p'), `${fmt(vt.log_concentration.spearman_rho)} / ${fmt(vt.log_concentration.p_value)}`]);
  if(s1.groups!==undefined)rows.push([t('一阶段诊断（中位 lag-1 / DW / HC3 比）'), `${fmt(s1.median_lag1_autocorrelation)} / ${fmt(s1.median_durbin_watson)} / ${fmt(s1.median_hc3_ratio)}`],[t('曲率标记组数 / 重复最小值组数'), `${fmt(s1.n_curvature_flags)} / ${fmt(s1.n_repeated_minimum)}`]);
  const thr=r.familywise_thresholds;if(thr)rows.push([t('同时区间阈值（Bonferroni / Scheffé）'), `${fmt(thr.bonferroni)} / ${fmt(thr.scheffe)}`]);
  return rows;}
function display(r){$('result').hidden=false;const box=r.box_constrained&&Object.keys(r.box_constrained).length?[[t('参数盒限制提示'),t('估计值受参数盒限制，区间可能偏窄/偏宽（')+Object.entries(r.box_constrained).map(([k,v])=>`${k}=${v}`).join(', ')+')']]:[];const prior=typeof r.prior_df==='number'?[[t('先验自由度 d0'),r.prior_df],[t('先验方差 s0²'),r.prior_variance]]:r.method==='adaptive-eb'?[[t('先验自由度 d0'),t('∞（方差齐性，合并）')],[t('先验方差 s0²'),r.prior_variance]]:[];const eb=r.method==='adaptive-eb'?[[t('稳健 EB 触发'), r.robust_eb===true?t('是（存在离群方差）'):t('否（退化为 R04 超参数）')]]:[];
  table($('summary'),[t('指标'),t('结果')],[...box,[t('状态'),r.status],[t('方法'),r.method],[t('单位'),r.units],[t('收缩系数'),r.shrinkage],...prior,...eb,[t('残差自由度'),r.residual_df],[t('ΔNLL 阈值'),r.delta_nll_threshold],[t('重启次数'),r.restarts],[t('初始 SSE'),r.initial_sse],[t('最终 SSE'),r.sse],[t('限制'),r.limitations??r.reason],...Object.entries(r.parameters??{}).map(([k,v])=>[k,`${fmt(v)}; boundary=${r.boundary[k]}`]),...Object.keys(r.parameters??{}).map(k=>[t(`${k} 95% 轮廓区间`),intervalText(r,k)]),...Object.keys(r.parameters??{}).map(k=>[t(`${k} 稳健区间（mHK 灵敏度）`),intervalText(r,k,'robust_profile_intervals')]),...Object.keys(r.parameters??{}).map(k=>[t(`${k} 同时区间（Scheffé, 4 参数）`),r.familywise_profile_intervals?.[k]?.scheffe?`${fmt(r.familywise_profile_intervals[k].scheffe.low)} – ${fmt(r.familywise_profile_intervals[k].scheffe.high)}`:'—'])]);
  if(r.groups){const eb=r.method==='adaptive-eb'&&Array.isArray(r.prior_df_group);const extra=['lag-1',t('HC3 比'),t('重复最小')];const headers=eb?[t('组'),t('浓度'),t('斜率'),t('方差'),t('权重'),t('自由度'),t('先验自由度(组)'),t('离群概率'),...extra]:[t('组'),t('浓度'),t('斜率'),t('方差'),t('权重'),t('自由度'),...extra];table($('groups'),headers,r.groups.map((g,i)=>{const e=[g.lag1_autocorrelation,g.hc3_ratio,g.repeated_minimum===true?t('是'):t('否')];return eb?[g.group,g.concentration,g.slope,g.variance,r.weights[i],g.df,r.prior_df_group?.[i],r.outlier_probability?.[i],...e]:[g.group,g.concentration,g.slope,g.variance,r.weights[i],g.df,...e];}));}
  table($('diagnostics'),[t('诊断项'),t('结果')],diagnosticRows(r));
  for(const [name,points] of Object.entries(r.profiles??{})){const h=document.createElement('h3');h.textContent=name;$('profiles').append(h);table($('profiles'),[t('参数值'),'SSE','ΔNLL',t('网格兼容')],points.map(p=>[p.value,p.sse,p.delta_nll,p.grid_compatible]));}
  if(r.cycles)table($('cycles'),[t('轮次'),'SSE',t('不一致点'),t('失败点')],r.cycles.map(c=>[c.cycle,c.sse,c.violations,c.failed_points]));}
let ready=false,busy=false;
function reset(){clear();$('status').textContent='';}
$('file').addEventListener('change',()=>{const f=$('file').files[0];$('file-name').textContent=f?f.name:(EN?'No file selected':'未选择文件');reset();});$('method').addEventListener('change',reset);
$('form').addEventListener('submit',async e=>{e.preventDefault();if(!ready||busy)return;clear();busy=true;$('run').disabled=true;$('file').disabled=true;$('method').disabled=true;$('status').textContent=t('正在计算…');try{const f=$('file').files[0];if(!f||f.size>480*1024)throw Error(t('请选择不超过480 KiB的 CSV'));const res=await fetch('./api/two-stage',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({csv:await f.text(),method:$('method').value})});const r=await res.json();if(!res.ok)throw Error(r.error??t('计算失败'));display(r);result=r;$('save').disabled=false;$('status').textContent=EN?`Completed: ${r.status}; profile intervals are conditional approximations (F reference), robust intervals use mHK (legacy HKSJ key) sensitivity, simultaneous intervals use Scheffé correction, and none is a global certificate.`:`计算结束：${r.status}；轮廓区间为条件近似（F 参考），稳健区间为 mHK（原 HKSJ 键）灵敏度，同时区间为 Scheffé 校正，非全局证书。`;}catch(e){clear();$('status').textContent=String(e.message);}finally{busy=false;$('run').disabled=!ready;$('file').disabled=false;$('method').disabled=false;}});
$('save').addEventListener('click',()=>{if(!result)return;const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='ecolab-two-stage.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
try{const res=await fetch('./api/two-stage/health');const h=await res.json();ready=res.ok&&h.version==='6.2.2'&&h.local===true;}catch{}$('health').textContent=ready?t('EcoLab 6.2.2 本地服务已连接'):t('静态网页无法运行 Python。请在项目根目录执行 npm run build:web，再执行 python -m validation.local_research_server，打开 http://127.0.0.1:4173/。');$('run').disabled=!ready;
