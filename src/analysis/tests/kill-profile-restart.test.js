import test from 'node:test';
import assert from 'node:assert/strict';
import { restartKillProfileFit } from '../kill-workflow.js';
const fit = objectiveValue => ({ objectiveValue, converged:true });
const assessed = { k: {status:'ASSESSED'} };
test('constraint improvement triggers restart and repeats scan',()=>{
 let calls=0;
 const r=restartKillProfileFit(fit(55.832), (f,c)=>{ calls++; if(f.objectiveValue>50)c.push({objective:49.168,parameters:{k:8}});return assessed; },(p)=>{assert.equal(p.k,8);return fit(49.168);});
 assert.equal(r.diagnostics.status,'GRID_CONSISTENT');assert.equal(r.diagnostics.restarts,1);assert.equal(calls,2);
});
test('failed restart is not assessed',()=>{
 const r=restartKillProfileFit(fit(10),(f,c)=>{c.push({objective:8,parameters:{}});return assessed;},()=>fit(10));assert.equal(r.diagnostics.status,'NOT_ASSESSED');assert.equal(r.diagnostics.restarts,0);
});
test('restart budget cannot certify unresolved scan',()=>{
 const r=restartKillProfileFit(fit(10),(f,c)=>{c.push({objective:f.objectiveValue-1,parameters:{}});return assessed;},()=>fit(9),0);assert.equal(r.diagnostics.status,'NOT_ASSESSED');
});
test('nonconverged constraint cannot certify',()=>{
 const r=restartKillProfileFit(fit(10),()=>({k:{status:'NOT_ASSESSED'}}),()=>{throw Error('unexpected')});assert.equal(r.diagnostics.status,'NOT_ASSESSED');
});
