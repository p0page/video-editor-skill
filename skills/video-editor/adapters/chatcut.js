// Read already available transcripts only. No recognition, project switching or writes.
(async function transcript({projectId, assetId, start_us=0, end_us}) {
  if (!projectId || !assetId || !Number.isSafeInteger(start_us) || start_us<0 ||
      !Number.isSafeInteger(end_us) || end_us<=start_us)
    throw new Error("Expected project, asset and a source interval in microseconds.");
  const desktop = eval(load("video-editor/desktop"));
  if (typeof desktop !== "function") throw new Error("Load the ChatCut Desktop adapter first.");
  const request = async (a,b) => {
    const r = await desktop("inspect_asset", {
      projectId, assetId, transcriptRanges:[[a,b]]
    });
    if (r.isError) throw new Error(r.content[0]?.text || "Cannot read asset");
    return JSON.parse(r.content[0].text);
  };
  const first = await request(start_us,end_us);
  const asset = first.asset;
  const track = asset.transcript ?? {};
  const result = {provider:"chatcut", source_id:assetId, state:track.state ?? "unknown",
                  note:track.note, transcript_ranges_us:[[start_us,end_us]], rows:[]};
  const seen = new Set();
  async function consume(page,a,b) {
    if (page.asset.contentSha256 !== asset.contentSha256 ||
        JSON.stringify(page.asset.transcript) !== JSON.stringify(track))
      throw new Error("Source or transcript changed during reading. Refresh.");
    // Read narrower windows when Desktop truncates a page without a revision token.
    if (page.transcriptPagination?.truncated) {
      if (b-a < 1000000) throw new Error("Transcript range remains truncated.");
      const mid = Math.floor((a+b)/2);
      await consume(await request(a,mid),a,mid);
      await consume(await request(mid,b),mid,b);
      return;
    }
    for (const w of page.transcript ?? []) {
      const id = JSON.stringify([w.segmentIndex,w.wordIndex,w.startUs,w.endUs,w.text]);
      if (seen.has(id)) continue;
      seen.add(id);
      result.rows.push({start_us:w.startUs,end_us:w.endUs,text:w.text,
        speaker:w.speaker,precision:w.timing ?? (w.wordIndex == null ? "segment" : "word"),segment:w.segmentIndex,word:w.wordIndex});
    }
  }
  await consume(first,start_us,end_us);
  return result;
})
