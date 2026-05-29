# WeChat Mini Repair

This folder contains the lightweight mechanic-facing WeChat mini-program shell.

## Current Scope

- query only
- result list
- original page-image preview
- share back to the query page

Not in this first version:

- upload
- parse latest
- sync chunks
- task list
- duplicate handling
- document-classification management

## Project Root

Use this directory as the mini-program project root:

```text
/home/hj/projects/repair-knowledge-assistant/apps/wechat-mini-repair
```

## Current API Base

The default API base is configured in `app.js`:

```text
https://web-query-test-repair-nowledge-kiqwtkdsqe.cn-beijing.fcapp.run
```

## Import Into WeChat DevTools

1. Open WeChat DevTools.
2. Choose "Import Project".
3. Set the project directory to:

   ```text
   /home/hj/projects/repair-knowledge-assistant/apps/wechat-mini-repair
   ```

4. The repo already includes `project.config.json`.
5. Replace the placeholder `appid` with:
   - a real mini-program `appid`, or
   - keep `touristappid` only for local preview where supported by your DevTools version
6. Open the default page `pages/query/index`.

## WeChat Admin Domain Checklist

Before real-device testing, add the final request domain to the mini-program
server-domain allowlist in WeChat admin.

Current request domain target:

```text
https://web-query-test-repair-nowledge-kiqwtkdsqe.cn-beijing.fcapp.run
```

Check all of these before real-device testing:

1. request domain is added in mini-program admin
2. HTTPS is valid and reachable on mobile network
3. `/mini/health` returns 200
4. `/mini/query` can answer a smoke query
5. page-image URLs used by query results are reachable from the mini-program

## First Smoke Query

After import, use one of these:

- `C113486`
- `B1FCD17`
- `AION Y`

Expected first-pass result:

- query page opens
- submit works
- result list renders
- page-image preview opens

## First DevTools Debug Checklist

Run this in order after import:

1. Open `pages/query/index`
2. Tap one quick sample chip
3. Confirm the textarea is filled automatically
4. Tap `检索资料`
5. Confirm loading text changes to the slower cloud-query hint
6. Confirm navigation jumps to the result page
7. Confirm at least one result card shows:
   - title
   - page label
   - snippet
   - source file
8. Tap the main page image
9. Confirm WeChat image preview opens
10. Tap `查看页图列表`
11. Confirm the image-viewer page opens
12. Confirm:
   - page count text updates while swiping
   - `上一张 / 下一张` works
   - `返回结果` works
13. Use `重新查询` or `复制问题` on the result page and confirm both behave as expected

Record the first failing step if anything breaks.

## First Real-Device Checklist

Repeat the same path on a real phone and note:

1. does the query page render cleanly without text overlap
2. how many seconds the query waits before results open
3. whether the first result card is readable without zooming
4. whether page images load on cellular and on Wi-Fi
5. whether sharing back to the query page preserves the question
6. whether any domain, TLS, or image-access errors appear

## Real-Device Validation Notes

Focus on these first:

1. query round-trip time
2. result readability on a narrow phone screen
3. page-image preview stability
4. share-back path to the query page
5. failures caused by domain allowlist or image access

## Known Risks

- Cloud FC query is still slow for core smoke queries, around 23 seconds in the
  current cloud test state.
- This first version still depends on the existing cloud page-image path and
  network accessibility.
- The mini-program is intentionally thin and does not yet have a custom
  mechanic-optimized response schema beyond the current lightweight `/mini/query`
  contract.
