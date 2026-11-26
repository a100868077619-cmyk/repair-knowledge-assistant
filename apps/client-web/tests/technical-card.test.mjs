import test from 'node:test';
import assert from 'node:assert/strict';
import { buildTechnicalCard, canBuildTechnicalCard } from '../src/api/index.js';

globalThis.window = {CLIENT_API_BASE:'/api'};
const requests = [];
globalThis.fetch = async (url, options) => {
  requests.push({url, options});
  return {ok:true, json:async()=>({card_status:'ready'})};
};

test('card builder requires exact brand and series plus a repair intent', () => {
  assert.equal(canBuildTechnicalCard({brand_id:'brand.aion', intent_text:'制动液'}), false);
  assert.equal(canBuildTechnicalCard({brand_id:'brand.aion', series_id:'series.v'}), false);
  assert.equal(canBuildTechnicalCard({brand_id:'brand.aion', series_id:'series.v', doc_type:'repair_manual'}), true);
  assert.equal(canBuildTechnicalCard({brand_id:'brand.aion', series_id:'series.v', intent_text:'制动液'}), true);
});

test('technical card posts catalog ids and intent, never label-only scope', async () => {
  await buildTechnicalCard({
    brand_id:'brand.aion',
    series_id:'series.aion.v',
    doc_type:'repair_manual',
    intent_text:'更换制动液',
  });
  const request = requests.at(-1);
  assert.equal(request.url, '/api/technical-card/demo');
  assert.equal(request.options.method, 'POST');
  assert.deepEqual(JSON.parse(request.options.body), {
    brand_id:'brand.aion',
    series_id:'series.aion.v',
    doc_type:'repair_manual',
    intent_text:'更换制动液',
    top_k:5,
  });
});

test('technical card sanitizes non-string scope fields into honest empty values', async () => {
  await buildTechnicalCard({brand_id:null, series_id:undefined, doc_type:42, intent_text:{}});
  const payload = JSON.parse(requests.at(-1).options.body);
  assert.deepEqual(payload, {
    brand_id:'', series_id:'', doc_type:'', intent_text:'', top_k:5,
  });
});
