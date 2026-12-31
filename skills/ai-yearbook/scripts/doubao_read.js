async function readDoubao(q) {
  // A closed set of read-only operations. The application handles its own session.
  if (!["doubao:", "chrome:"].includes(location.protocol) || location.hostname !== "doubao-chat" ||
      location.pathname !== "/chat" || !["chats", "messages"].includes(q.kind)) {
    return {error:"shape"};
  }
  if (document.readyState === "loading") return {error:"ready"};
  const list = q.kind === "chats";
  const name = list ? "pull_recent_conv_chain" : "pull_singe_chain"; // spelling in the desktop protocol
  const input = list ? {
    conv_version:q.cursor, limit:20, message_count_per_conv:0, ext:{}, api_version:1,
    direction:q.cursor === 0 ? 3 : 1,
    option:{not_need_message:true, need_complete_conversation:true, need_coco_bot:true,
            need_pc_pin_chain:true, pc_pin_query_type:0, exclude_archive:true, only_archive:false}
  } : {
    conversation_id:q.cid, anchor_index:q.anchor, conversation_type:q.ctype,
    direction:1, limit:50, ext:{}, filter:{index_list:[]}, evaluate_ab_params:"", evaluate_common_params:""
  };
  const body = {cmd:list ? 3200 : 3100, sequence_id:q.sequence, channel:2, version:"1",
                uplink_body:{[name+"_uplink_body"]: input}};
  // Public application number in the inline page configuration; no query strings or account data.
  const aid = Array.from(document.scripts)
    .filter(el => !el.src)
    .map(el => el.textContent.match(/\b["']?aid["']?\s*:\s*["']?(\d{5,8})\b/)?.[1])
    .find(Boolean);
  if (!aid) return {error:"app_config"};
  // Without samantha_web the service substitutes legacy summaries for full text blocks.
  const params = new URLSearchParams({aid, device_platform:"web", samantha_web:"1"});
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 40000);
  let data;
  try {
    const response = await fetch("https://www.doubao.com/im/chain/" + (list ? "recent_conv" : "single") + "?" + params, {
      method:"POST", headers:{"Content-Type":"application/json; encoding=utf-8"},
      body:JSON.stringify(body), credentials:"include", redirect:"error", signal:controller.signal
    });
    if (!response.ok) return {error:response.status >= 500 ? "busy" : "refused"};
    data = await response.json();
  } catch (e) {
    return {error:e.name === "AbortError" ? "timeout" : "network"};
  } finally {
    clearTimeout(timer);
  }
  if (Number(data.status_code) === 712010202) return {error:"app_config"};
  if (data.status_code != null && Number(data.status_code) !== 0) return {error:"account"};
  const result = data.downlink_body?.[name+"_downlink_body"];
  if (!result || ![true,false,0,1].includes(result.has_more)) return {error:"shape"};
  const more = !!result.has_more;
  const id = value => {
    if (typeof value === "number" && !Number.isSafeInteger(value)) throw Error("precision");
    if (!/^\d+$/.test(String(value))) throw Error("field");
    return String(value);
  };
  if (list) {
    if (!Array.isArray(result.cells)) return {error:"shape"};
    return {more, next:more ? id(result.next_conv_version) : null,
      rows:result.cells.map(cell => {
        const c = cell.conversation;
        return {conversation_id:id(c.conversation_id), title:String(c.name || "新对话"),
                conversation_type:id(c.conversation_type || 3), updated:id(c.update_time || 0)};
      })};
  }
  const ignored = new Set([10040,10025,10091,10085,10056,10084,10019,10024,10053,20000]);
  const labels = {10052:"[附件]",10010:"[生成图片]",2074:"[生成内容]",10050:"[视频]",
                  10063:"[文件]",10017:"[卡片]",10006:"[阅读链接]"};
  function message(m) {
    const parts = [], blocks = [];
    for (const b of m.content_block || []) {
      const kind = Number(id(b.block_type));
      blocks.push(kind);
      if (kind === 10000) {
        const text = b.content?.text_block?.text;
        if (typeof text === "string" && text.trim()) parts.push(text.trimEnd());
      } else if (kind === 10052 && b.content?.attachment_block?.attachments?.length) {
        for (const item of b.content.attachment_block.attachments)
          parts.push(Number(item.type) === 1 ? "[图片]" : "[附件]");
      } else if (kind === 2074 && b.content?.creation_block?.creations?.length) {
        for (const item of b.content.creation_block.creations)
          parts.push(({1:"[生成图片]",2:"[生成视频]"})[item.type] || "[生成内容]");
      } else if (kind === 10010 && b.content?.gen_image_block?.images?.length) {
        parts.push("[生成图片 " + b.content.gen_image_block.images.length + " 张]");
      } else if (!ignored.has(kind)) {
        parts.push(labels[kind] || "[块"+kind+"]");
      }
    }
    const type = Number(id(m.content_type));
    if (!parts.length && !blocks.length && type === 20 && typeof m.content === "string") {
      let entities;
      try { entities = JSON.parse(m.content)?.entities; } catch { /* opaque legacy card */ }
      if (Array.isArray(entities)) for (const item of entities) {
        const c = item?.entity_content;
        parts.push(c?.image ? "[图片]" : (c?.video || c?.video_info) ? "[视频]" : "[内容卡片]");
      }
    }
    if (!parts.length && !blocks.length && [1,9999].includes(type) && typeof m.content === "string" && m.content.trim()) {
      const raw = m.content.trim();
      if (raw.startsWith("{")) {
        const legacy = JSON.parse(raw);
        if (typeof legacy.text === "string" && legacy.text.trim()) parts.push(legacy.text);
      } else if (!raw.startsWith("[")) parts.push(raw);
    }
    if (!parts.length && [67,100,9999].includes(type) && !blocks.length) {
      const brief = m.ext?.brief;
      if (typeof brief === "string" && brief.trim() && !/https?:|data:|^[\[{]"/i.test(brief.trim()))
        parts.push(brief.trim());
    }
    const label = {9999:blocks.length && blocks.every(k => ignored.has(k)) ? "[过程信息]" : "[卡片]",20:"[内容卡片]",10:"[图片]",67:"[卡片]",100:"[卡片]",84:"[卡片]"}[type] ||
      (blocks.length && blocks.every(k => ignored.has(k)) ? "[过程信息]" : "[空消息]");
    const sender = {1:"我",2:"豆包"}[m.user_type];
    if (!sender || (m.conversation_id != null && id(m.conversation_id) !== q.cid)) throw Error("invalid");
    return {message_id:id(m.message_id), msg_index:id(m.index_in_conv), ts:id(m.create_time),
            sender, content_type:String(type), block_types:blocks.join("|"), text:parts.join("\n") || label};
  }
  if (!Array.isArray(result.messages) && (more || result.messages != null)) return {error:"shape"};
  if (result.messages?.some(m => Number(m.content_type) === 800)) return {error:"incomplete"};
  return {more, rows:(result.messages || []).map(message)};
}
