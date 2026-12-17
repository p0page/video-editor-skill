# Record a sampled decision

Use this only to document an exception from [local checks](checks.md). Pending items can remain open. In a draft, a specific written reason keyed by pending ID in `decisions` records an explanation only. On readback use a fresh [ChatCut preview](../adapters/chatcut.md#timeline-operations) or [FCP render](../adapters/fcp.md) from the same timeline revision and the [native reader](native-audio.md). Pass the actual timeline ID, actual render start and the IDs being inspected. Here `start_us` and `end_us` are relative to that clip.

```javascript
const receipt = await eval(load("video-editor/watch"))({
  project: projectId, path: clipPath, start_us, end_us, listen: true, review: true,
  preview: {timeline_id: timelineId, from_frame: actualRenderStart, ids: window.ids}
});
store("video-editor/current-review", receipt);
```

If recording a sampled decision, supply `decisions[id] = {reason, receipt}` for each individually justified exception. The reason should state what you observed and why the edit works. Reuse a receipt only for the IDs and samples it covers. Check delivered timestamps against the output. Never manufacture receipts or bulk-clear alerts.

A review requires nearby pictures bracketing the cut where possible. Sync, spacing and speech also require sound at the boundary. The receipt records sampled coverage only. It cannot prove continuous viewing or a correct interpretation. A changed local edit, source or mix invalidates related IDs. If a preview is unavailable, silent or truncated, report outstanding timestamps and actual coverage. Use the current project state for any correction.
