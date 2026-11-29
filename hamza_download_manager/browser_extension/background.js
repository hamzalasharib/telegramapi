// HDM bridge: talks ONLY to the local app on 127.0.0.1 with the user's token.
async function cfg() { return await chrome.storage.local.get(["token", "intercept"]); }
async function sendToHDM(url, filename) {
  const { token } = await cfg();
  if (!token) { notify("HDM: set your token first", "Open the HDM extension popup and paste the token from HDM Settings."); return false; }
  try {
    const r = await fetch("http://127.0.0.1:8765/download", {
      method: "POST", headers: {"Content-Type": "application/json", "X-HDM-Token": token},
      body: JSON.stringify({url, filename: filename || ""})});
    const j = await r.json();
    if (j.ok) { notify("Sent to HDM", url.slice(0, 80)); return true; }
    notify("HDM rejected the download", j.error || ""); return false;
  } catch (e) { notify("HDM is not running", "Start Hamza Download Manager on your PC first."); return false; }
}
function notify(title, message) { chrome.notifications.create({type: "basic", iconUrl: "icon128.png", title, message}); }
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({id: "hdm-link", title: "Download with HDM", contexts: ["link"]});
  chrome.contextMenus.create({id: "hdm-media", title: "Download with HDM", contexts: ["video", "audio", "image"]});
});
chrome.contextMenus.onClicked.addListener((info) => {
  const url = info.linkUrl || info.srcUrl;
  if (url) sendToHDM(url, "");
});
// Intercept normal browser downloads only when the user enabled it in the popup.
chrome.downloads.onCreated.addListener(async (item) => {
  const { intercept } = await cfg();
  if (!intercept || !item.url || item.url.startsWith("blob:") || item.url.startsWith("data:")) return;
  const ok = await sendToHDM(item.url, item.filename ? item.filename.split(/[\\/]/).pop() : "");
  if (ok) { chrome.downloads.cancel(item.id); chrome.downloads.erase({id: item.id}); }
});
