import test from 'node:test';
import assert from 'node:assert/strict';
import { getQueryFilters, runQuery, rawDocSearch } from '../src/api/index.js';

globalThis.window = {CLIENT_API_BASE:'/api'};
const requests = [];
globalThis.fetch = async (url, options) => {
  requests.push({url,options});
  return {ok:true,json:async()=> url.includes('/catalog/tree/') ? {
    brand:{name_cn:'埃安',name_en:'AION'},
    series:[{series_id:'series.v',name_cn:'V'}],
  } : {results:[]}};
};

test('selected catalog ids override stale labels and preserve a qualified short model', async () => {
  const filters = await getQueryFilters({brand_id:'brand.aion',series_id:'series.v',brand:'其他品牌',model:'V',doc_type:'repair_manual'});
  assert.deepEqual(filters,{brand:'埃安',model:'AION V',doc_type:'repair_manual'});
  await runQuery('维修手册',filters,{autoRelaxFilters:false});
  const payload = JSON.parse(requests.at(-1).options.body);
  assert.deepEqual(payload.filters,filters);
  assert.equal(payload.auto_relax_filters,false);
});

test('invalid selected series fails instead of searching another car', async () => {
  await assert.rejects(getQueryFilters({brand_id:'brand.aion',series_id:'series.invalid'}),/不属于/);
  await assert.rejects(getQueryFilters({series_id:'series.v'}),/需要选择品牌/);
});

test('original lookup sends catalog identity and document type to the backend', async () => {
  await rawDocSearch('制动液',{brand_id:'brand.aion',series_id:'series.v',doc_type:'repair_manual'});
  const params = new URL(requests.at(-1).url,'http://localhost').searchParams;
  assert.equal(params.get('q'),'制动液');
  assert.equal(params.get('brand_id'),'brand.aion');
  assert.equal(params.get('series_id'),'series.v');
  assert.equal(params.get('doc_type'),'repair_manual');
});
