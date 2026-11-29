const $ = id => document.getElementById(id);
chrome.storage.local.get(["token","intercept"], v => { $("token").value = v.token||""; $("intercept").checked = !!v.intercept; });
$("save").onclick = () => { chrome.storage.local.set({token: $("token").value.trim(), intercept: $("intercept").checked}, () => $("status").textContent = "Saved."); };
$("current").onclick = async () => {
  const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
  const { token } = await chrome.storage.local.get(["token"]);
  try {
    const r = await fetch("http://127.0.0.1:8765/download", {method:"POST",
      headers:{"Content-Type":"application/json","X-HDM-Token":token||""},
      body: JSON.stringify({url: tab.url, filename: ""})});
    const j = await r.json(); $("status").textContent = j.ok ? "Sent to HDM." : ("Failed: " + (j.error||"is HDM running?"));
  } catch(e) { $("status").textContent = "HDM is not running."; }
};
