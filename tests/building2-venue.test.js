import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { VenueRouter } from '../src/core/VenueRouter.js';

const read = (p) => JSON.parse(readFileSync(new URL(`../public/${p}`, import.meta.url), 'utf8'));

test('2号館マップ: 本番の会場名がすべて結び付く', () => {
  const data = read('data.json');
  const router = new VenueRouter(read('venues/building2/venue_map.json'));
  const rooms = data.shows.map((s) => s['会場(部屋)']);
  assert.deepEqual(router.unknownRooms(rooms), []);
});

test('2号館マップ: 階をまたぐルートが取れる', () => {
  const router = new VenueRouter(read('venues/building2/venue_map.json'));
  const r = router.route('第7会議室', '第8会議室');
  assert.ok(r);
  assert.equal(r.from, '第7会議室');
  assert.equal(r.to, '第8会議室');
  assert.ok(r.segments.length >= 2);
  assert.equal(r.segments[0].floor.id, '5F');
  assert.equal(r.segments.at(-1).floor.id, '6F');
});

test('2号館マップ: 同一階のルートが取れる', () => {
  const router = new VenueRouter(read('venues/building2/venue_map.json'));
  const r = router.route('第6会議室', '第22会議室');
  assert.ok(r);
  assert.equal(r.segments.length, 1);
  assert.equal(r.segments[0].floor.id, '2F');
});
