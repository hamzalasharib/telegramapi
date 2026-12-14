(function(){
"use strict";
var panel=document.querySelector('.panel'),out=document.getElementById('out'),wrap=document.getElementById('outwrap');
if(!panel)return;
function v(id){var e=document.getElementById('in-'+id);return e?e.value:''}
function n(id){return parseFloat(v(id))||0}
function show(x){out.innerHTML='';if(x instanceof Node)out.appendChild(x);else out.textContent=String(x);wrap.classList.add('show');wrap.scrollIntoView({behavior:'smooth',block:'nearest'})}
function err(m){show('Error: '+m)}
function nums(s){return (s.match(/-?\d+(\.\d+)?/g)||[]).map(Number)}
function fmt(x){return Math.round(x*100)/100}
function lines(s){return s.split(/\r?\n/)}
function esc(s){return s.replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function rand(a,b){return Math.floor(Math.random()*(b-a+1))+a}
function pick(a){return a[Math.floor(Math.random()*a.length)]}
function shuffle(a){a=a.slice();for(var i=a.length-1;i>0;i--){var j=Math.floor(Math.random()*(i+1)),t=a[i];a[i]=a[j];a[j]=t}return a}
function file(id){var e=document.getElementById('in-'+id);return e&&e.files&&e.files[0]}
function needFile(){var f=file('file');if(!f)throw new Error('Please choose a file first.');return f}
function readFile(f,mode){return new Promise(function(res,rej){var r=new FileReader();r.onload=function(){res(r.result)};r.onerror=rej;if(mode==='data')r.readAsDataURL(f);else if(mode==='buf')r.readAsArrayBuffer(f);else r.readAsText(f)})}
function loadImg(src){return new Promise(function(res,rej){var i=new Image();i.onload=function(){res(i)};i.onerror=rej;i.src=src})}
async function imgCanvas(){var f=needFile(),src=await readFile(f,'data'),img=await loadImg(src);return{img:img,f:f}}
function canvasOut(c,name){var d=document.createElement('div');d.appendChild(c);var a=document.createElement('a');a.textContent='Download image';a.style.cssText='display:inline-block;margin-top:10px;color:#6D28D9;font-weight:800';a.href=c.toDataURL('image/png');a.download=name||'hamzaeditz-image.png';d.appendChild(document.createElement('br'));d.appendChild(a);return d}
var E={
wordcount:function(){var t=v('text'),w=t.trim()?t.trim().split(/\s+/).length:0;return 'Words: '+w+'\nCharacters: '+t.length+'\nCharacters (no spaces): '+t.replace(/\s/g,'').length+'\nSentences: '+(t.match(/[.!?]+/g)||[]).length+'\nParagraphs: '+(t.trim()?t.trim().split(/\n\s*\n/).length:0)+'\nReading time: '+Math.max(1,Math.ceil(w/200))+' min'},
case:function(){var t=v('text');return 'UPPERCASE:\n'+t.toUpperCase()+'\n\nlowercase:\n'+t.toLowerCase()+'\n\nTitle Case:\n'+t.toLowerCase().replace(/\b\w/g,function(c){return c.toUpperCase()})+'\n\nSentence case:\n'+t.toLowerCase().replace(/(^\s*\w|[.!?]\s*\w)/g,function(c){return c.toUpperCase()})+'\n\ncamelCase:\n'+t.toLowerCase().replace(/[^a-z0-9]+(.)/g,function(m,c){return c.toUpperCase()}).replace(/[^a-z0-9]/g,'')},
dedupe:function(){var seen={},o=[];lines(v('text')).forEach(function(l){if(!seen[l]){seen[l]=1;o.push(l)}});return o.join('\n')},
sortlines:function(){var l=lines(v('text')).filter(function(x){return x.trim()});return 'A to Z:\n'+l.slice().sort().join('\n')+'\n\nZ to A:\n'+l.slice().sort().reverse().join('\n')+'\n\nBy length:\n'+l.slice().sort(function(a,b){return a.length-b.length}).join('\n')},
reverse:function(){var t=v('text');return 'Characters:\n'+t.split('').reverse().join('')+'\n\nWords:\n'+t.split(/\s+/).reverse().join(' ')+'\n\nLines:\n'+lines(t).reverse().join('\n')},
spaces:function(){return v('text').replace(/[ \t]+/g,' ').replace(/\n{3,}/g,'\n\n').split('\n').map(function(l){return l.trim()}).join('\n').trim()},
replace:function(){if(!v('find'))throw new Error('Enter text to find.');return v('text').split(v('find')).join(v('repl'))},
slug:function(){return v('text').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')},
lorem:function(){var words='lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor incididunt ut labore et dolore magna aliqua enim ad minim veniam'.split(' '),c=Math.max(1,n('count')),u=v('unit'),o=[];
function sent(){var s=[];for(var i=0;i<rand(7,13);i++)s.push(pick(words));return s.join(' ').replace(/^./,function(x){return x.toUpperCase()})+'.'}
if(u==='words'){for(var i=0;i<c;i++)o.push(pick(words));return o.join(' ')}
if(u==='sentences'){for(var i=0;i<c;i++)o.push(sent());return o.join(' ')}
for(var p=0;p<c;p++){var ss=[];for(var j=0;j<4;j++)ss.push(sent());o.push(ss.join(' '))}return o.join('\n\n')},
emails:function(){return (v('text').match(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g)||[]).join('\n')||'No emails found.'},
urls:function(){return (v('text').match(/https?:\/\/[^\s"'<>]+/g)||[]).join('\n')||'No URLs found.'},
numbers:function(){return nums(v('text')).join('\n')||'No numbers found.'},
lines:function(){var l=lines(v('text'));return 'Total lines: '+l.length+'\nEmpty lines: '+l.filter(function(x){return !x.trim()}).length+'\nLongest line: '+Math.max.apply(null,l.map(function(x){return x.length}).concat([0]))+' characters'},
diff:function(){var a=lines(v('text')),b=lines(v('text2')),o=[];for(var i=0;i<Math.max(a.length,b.length);i++){if(a[i]===b[i])o.push('  '+(a[i]||''));else{if(a[i]!==undefined)o.push('- '+a[i]);if(b[i]!==undefined)o.push('+ '+b[i])}}return o.join('\n')},
striphtml:function(){var d=document.createElement('div');d.innerHTML=v('text');return d.textContent},
linenumbers:function(){return lines(v('text')).map(function(l,i){return (i+1)+'. '+l}).join('\n')},
shufflelines:function(){return shuffle(lines(v('text')).filter(function(x){return x.trim()})).join('\n')},
repeat:function(){return Array(Math.max(1,Math.min(1000,n('count')))).fill(v('text')).join('\n')},
base64:function(){return v('mode')==='encode'?btoa(unescape(encodeURIComponent(v('text')))):decodeURIComponent(escape(atob(v('text').trim())))},
urlenc:function(){return v('mode')==='encode'?encodeURIComponent(v('text')):decodeURIComponent(v('text'))},
htmlent:function(){if(v('mode')==='encode')return esc(v('text'));var d=document.createElement('textarea');d.innerHTML=v('text');return d.value},
binary:function(){if(v('mode')==='encode')return v('text').split('').map(function(c){return c.charCodeAt(0).toString(2).padStart(8,'0')}).join(' ');return v('text').trim().split(/\s+/).map(function(b){return String.fromCharCode(parseInt(b,2))}).join('')},
hex:function(){if(v('mode')==='encode')return Array.from(new TextEncoder().encode(v('text'))).map(function(b){return b.toString(16).padStart(2,'0')}).join(' ');var h=v('text').replace(/[^0-9a-f]/gi,'');var bytes=[];for(var i=0;i<h.length;i+=2)bytes.push(parseInt(h.substr(i,2),16));return new TextDecoder().decode(new Uint8Array(bytes))},
rot13:function(){return v('text').replace(/[a-z]/gi,function(c){var b=c<='Z'?65:97;return String.fromCharCode((c.charCodeAt(0)-b+13)%26+b)})},
caesar:function(){var s=n('shift');return v('text').replace(/[a-z]/gi,function(c){var b=c<='Z'?65:97;return String.fromCharCode((c.charCodeAt(0)-b+s%26+26)%26+b)})},
morse:function(){var map={A:'.-',B:'-...',C:'-.-.',D:'-..',E:'.',F:'..-.',G:'--.',H:'....',I:'..',J:'.---',K:'-.-',L:'.-..',M:'--',N:'-.',O:'---',P:'.--.',Q:'--.-',R:'.-.',S:'...',T:'-',U:'..-',V:'...-',W:'.--',X:'-..-',Y:'-.--',Z:'--..',1:'.----',2:'..---',3:'...--',4:'....-',5:'.....',6:'-....',7:'--...',8:'---..',9:'----.',0:'-----'};
if(v('mode')==='encode')return v('text').toUpperCase().split('').map(function(c){return c===' '?'/':map[c]||''}).join(' ');
var rev={};Object.keys(map).forEach(function(k){rev[map[k]]=k});return v('text').split(' / ').map(function(w){return w.trim().split(/\s+/).map(function(c){return rev[c]||''}).join('')}).join(' ')},
unicode:function(){return v('text').split('').map(function(c){return c+'  U+'+c.codePointAt(0).toString(16).toUpperCase().padStart(4,'0')+'  '+c.codePointAt(0)}).join('\n')},
jwt:function(){var p=v('text').trim().split('.');if(p.length<2)throw new Error('Paste a valid JWT.');function dec(s){s=s.replace(/-/g,'+').replace(/_/g,'/');while(s.length%4)s+='=';return JSON.stringify(JSON.parse(decodeURIComponent(escape(atob(s)))),null,2)}return 'HEADER\n'+dec(p[0])+'\n\nPAYLOAD\n'+dec(p[1])},
query:function(){var t=v('text'),q=t.indexOf('?')>-1?t.split('?')[1]:t,o=[];new URLSearchParams(q).forEach(function(val,k){o.push(k+' = '+val)});return o.join('\n')||'No parameters found.'},
color:function(){var t=v('text').trim(),r,g,b,m;
if(m=t.match(/^#?([0-9a-f]{6})$/i)){r=parseInt(m[1].slice(0,2),16);g=parseInt(m[1].slice(2,4),16);b=parseInt(m[1].slice(4,6),16)}
else if(m=t.match(/(\d+)\D+(\d+)\D+(\d+)/)){r=+m[1];g=+m[2];b=+m[3]}else throw new Error('Enter a HEX or RGB color.');
var hex='#'+[r,g,b].map(function(x){return x.toString(16).padStart(2,'0')}).join('').toUpperCase();
var mx=Math.max(r,g,b)/255,mn=Math.min(r,g,b)/255,l=(mx+mn)/2,d=mx-mn,s=d?d/(1-Math.abs(2*l-1)):0,h=0;
if(d){if(mx===r/255)h=60*(((g-b)/255/d)%6);else if(mx===g/255)h=60*((b-r)/255/d+2);else h=60*((r-g)/255/d+4)}if(h<0)h+=360;
var d2=document.createElement('div');d2.innerHTML='<div style="height:90px;border-radius:12px;background:'+hex+';margin-bottom:12px"></div>';d2.appendChild(document.createTextNode('HEX: '+hex+'\nRGB: rgb('+r+', '+g+', '+b+')\nHSL: hsl('+Math.round(h)+', '+Math.round(s*100)+'%, '+Math.round(l*100)+'%)'));return d2},
jsonfmt:function(){return JSON.stringify(JSON.parse(v('text')),null,2)},
jsonmin:function(){return JSON.stringify(JSON.parse(v('text')))},
jsoncsv:function(){var a=JSON.parse(v('text'));if(!Array.isArray(a))throw new Error('JSON must be an array of objects.');var keys=[];a.forEach(function(o){Object.keys(o).forEach(function(k){if(keys.indexOf(k)<0)keys.push(k)})});
function cell(x){x=x==null?'':String(x);return /[",\n]/.test(x)?'"'+x.replace(/"/g,'""')+'"':x}
return keys.join(',')+'\n'+a.map(function(o){return keys.map(function(k){return cell(o[k])}).join(',')}).join('\n')},
csvjson:function(){var l=lines(v('text')).filter(Boolean),h=l[0].split(',').map(function(x){return x.trim()});return JSON.stringify(l.slice(1).map(function(row){var c=row.split(','),o={};h.forEach(function(k,i){o[k]=(c[i]||'').trim()});return o}),null,2)},
xmlfmt:function(){var d=0;return v('text').replace(/>\s*</g,'>\n<').split('\n').map(function(l){if(l.match(/^<\//))d--;var o='  '.repeat(Math.max(0,d))+l.trim();if(l.match(/^<[^!?\/][^>]*[^\/]>$/))d++;return o}).join('\n')},
sqlfmt:function(){return v('text').replace(/\s+/g,' ').replace(/\b(SELECT|FROM|WHERE|GROUP BY|ORDER BY|HAVING|LIMIT|JOIN|LEFT JOIN|RIGHT JOIN|INNER JOIN|UNION|INSERT INTO|VALUES|UPDATE|SET|DELETE FROM)\b/gi,'\n$1').replace(/\b(AND|OR)\b/gi,'\n  $1').trim()},
cssmin:function(){return v('text').replace(/\/\*[\s\S]*?\*\//g,'').replace(/\s+/g,' ').replace(/\s*([{}:;,>])\s*/g,'$1').replace(/;}/g,'}').trim()},
jsmin:function(){return v('text').replace(/\/\*[\s\S]*?\*\//g,'').replace(/^\s*\/\/.*$/gm,'').replace(/\s+/g,' ').replace(/\s*([{}();,:=+\-*\/%<>!&|])\s*/g,'$1').trim()},
htmlmin:function(){return v('text').replace(/<!--[\s\S]*?-->/g,'').replace(/>\s+</g,'><').replace(/\s{2,}/g,' ').trim()},
regex:function(){var re=new RegExp(v('pattern'),v('flags')||'g'),m=v('text').match(re);return m?m.length+' match(es):\n'+m.join('\n'):'No matches.'},
cron:function(){var p=v('text').trim().split(/\s+/);if(p.length!==5)throw new Error('Cron needs 5 parts: minute hour day month weekday.');
return 'Minute: '+p[0]+'\nHour: '+p[1]+'\nDay of month: '+p[2]+'\nMonth: '+p[3]+'\nDay of week: '+p[4]+'\n\nRuns at minute '+p[0]+' of hour '+p[1]+', on day '+p[2]+' of month '+p[3]+', weekday '+p[4]+'. (* means every)'},
timestamp:function(){var t=v('text').trim();if(!t)return 'Now:\nUnix seconds: '+Math.floor(Date.now()/1000)+'\nUnix milliseconds: '+Date.now()+'\nDate: '+new Date().toString();
if(/^\d+$/.test(t)){var ms=t.length>11?+t:+t*1000;return new Date(ms).toString()+'\nISO: '+new Date(ms).toISOString()}
var d=new Date(t);if(isNaN(d))throw new Error('Enter a Unix timestamp or a date.');return 'Unix seconds: '+Math.floor(d.getTime()/1000)+'\nISO: '+d.toISOString()},
uuid:function(){var o=[];for(var i=0;i<Math.max(1,Math.min(100,n('count')));i++)o.push(crypto.randomUUID());return o.join('\n')},
randomid:function(){var chars='abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789',o=[];for(var i=0;i<n('count');i++){var s='';for(var j=0;j<n('len');j++)s+=chars[rand(0,chars.length-1)];o.push(s)}return o.join('\n')},
mdhtml:function(){return v('text').split(/\n{2,}/).map(function(b){b=b.trim();if(b.startsWith('### '))return '<h3>'+esc(b.slice(4))+'</h3>';if(b.startsWith('## '))return '<h2>'+esc(b.slice(3))+'</h2>';if(b.startsWith('# '))return '<h1>'+esc(b.slice(2))+'</h1>';
if(/^- /m.test(b))return '<ul>\n'+b.split('\n').map(function(l){return '<li>'+esc(l.replace(/^- /,''))+'</li>'}).join('\n')+'\n</ul>';
return '<p>'+esc(b).replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>').replace(/\*(.+?)\*/g,'<em>$1</em>').replace(/\[(.+?)\]\((.+?)\)/g,'<a href="$2">$1</a>')+'</p>'}).join('\n')},
htmlmd:function(){return v('text').replace(/<h1[^>]*>(.*?)<\/h1>/gi,'# $1\n\n').replace(/<h2[^>]*>(.*?)<\/h2>/gi,'## $1\n\n').replace(/<h3[^>]*>(.*?)<\/h3>/gi,'### $1\n\n').replace(/<strong[^>]*>(.*?)<\/strong>/gi,'**$1**').replace(/<em[^>]*>(.*?)<\/em>/gi,'*$1*').replace(/<a[^>]*href="([^"]*)"[^>]*>(.*?)<\/a>/gi,'[$2]($1)').replace(/<li[^>]*>(.*?)<\/li>/gi,'- $1\n').replace(/<p[^>]*>(.*?)<\/p>/gi,'$1\n\n').replace(/<[^>]+>/g,'').trim()},
ua:function(){var t=v('text')||navigator.userAgent;var browser=/Edg\//.test(t)?'Edge':/OPR\//.test(t)?'Opera':/Chrome\//.test(t)?'Chrome':/Firefox\//.test(t)?'Firefox':/Safari\//.test(t)?'Safari':'Unknown';
var os=/Windows/.test(t)?'Windows':/Android/.test(t)?'Android':/iPhone|iPad/.test(t)?'iOS':/Mac OS/.test(t)?'macOS':/Linux/.test(t)?'Linux':'Unknown';
return 'Browser: '+browser+'\nOperating system: '+os+'\nMobile: '+(/Mobile|Android|iPhone/.test(t)?'Yes':'No')+'\n\n'+t},
httpstatus:function(){var map={200:'OK — request succeeded',201:'Created',204:'No Content',301:'Moved Permanently',302:'Found (temporary redirect)',304:'Not Modified',400:'Bad Request',401:'Unauthorized',403:'Forbidden',404:'Not Found',405:'Method Not Allowed',408:'Request Timeout',409:'Conflict',410:'Gone',418:"I'm a teapot",422:'Unprocessable Content',429:'Too Many Requests',500:'Internal Server Error',502:'Bad Gateway',503:'Service Unavailable',504:'Gateway Timeout'};return v('text')+': '+(map[v('text').trim()]||'Unknown or uncommon status code')},
password:function(){var chars='abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*()-_=+',o=[];for(var i=0;i<n('count');i++){var s='';var arr=new Uint32Array(n('len'));crypto.getRandomValues(arr);arr.forEach(function(x){s+=chars[x%chars.length]});o.push(s)}return o.join('\n')},
passstrength:function(){var t=v('text'),score=0;if(t.length>=8)score++;if(t.length>=12)score++;if(/[a-z]/.test(t)&&/[A-Z]/.test(t))score++;if(/\d/.test(t))score++;if(/[^A-Za-z0-9]/.test(t))score++;
return 'Strength: '+['Very weak','Weak','Fair','Good','Strong','Excellent'][score]+' ('+score+'/5)\nLength: '+t.length+'\nTip: use 12+ characters with upper, lower, numbers and symbols, or a passphrase.'},
hash:async function(){var data=new TextEncoder().encode(v('text')),o=[];for(var alg of['SHA-1','SHA-256','SHA-384','SHA-512']){var h=await crypto.subtle.digest(alg,data);o.push(alg+': '+Array.from(new Uint8Array(h)).map(function(b){return b.toString(16).padStart(2,'0')}).join(''))}return o.join('\n\n')},
token:function(){var arr=new Uint8Array(Math.max(8,n('bytes')));crypto.getRandomValues(arr);return Array.from(arr).map(function(b){return b.toString(16).padStart(2,'0')}).join('')},
passphrase:function(){var w='apple river mountain silver coffee garden rocket pencil window bridge forest ocean tiger lemon crystal harbor meadow velvet thunder copper island marble sunset walnut breeze canyon dolphin ember falcon glacier harvest ivory jungle kettle lagoon magnet nectar orchid pepper quartz ribbon saddle timber umbra violet willow yellow zephyr'.split(' ');var o=[];for(var i=0;i<n('words');i++)o.push(pick(w));return o.join('-')+rand(10,99)},
pin:function(){var o=[];for(var i=0;i<n('count');i++){var s='';for(var j=0;j<n('len');j++)s+=rand(0,9);o.push(s)}return o.join('\n')},
emailvalid:function(){var ok=/^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/.test(v('text').trim());return ok?'Valid email format.':'Not a valid email format. Check for spaces, a missing @ or a missing domain.'},
mask:function(){return v('text').replace(/[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+)/g,'***@$1').replace(/\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b/g,'**** **** **** ****').replace(/(\+?\d[\d\s-]{8,}\d)/g,'*** *** ****')},
basicauth:function(){return 'Authorization: Basic '+btoa(v('user')+':'+v('pass'))},
secret:function(){var pats=[[/sk-[A-Za-z0-9]{20,}/g,'API key'],[/ghp_[A-Za-z0-9]{20,}/g,'GitHub token'],[/AKIA[0-9A-Z]{16}/g,'AWS access key'],[/-----BEGIN [A-Z ]*PRIVATE KEY-----/g,'Private key'],[/\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b/g,'Card number']],o=[];
pats.forEach(function(p){var m=v('text').match(p[0]);if(m)o.push(p[1]+': '+m.length+' found')});return o.length?'Warning — possible secrets:\n'+o.join('\n')+'\n\nRemove these before sharing.':'No common secret patterns found.'},
percent:function(){return n('b')+'% of '+n('a')+' = '+fmt(n('a')*n('b')/100)+'\n'+n('a')+' is '+fmt(n('a')/n('b')*100)+'% of '+n('b')+'\nChange from '+n('a')+' to '+n('b')+': '+fmt((n('b')-n('a'))/n('a')*100)+'%'},
age:function(){var d=new Date(v('dob'));if(isNaN(d))throw new Error('Choose your date of birth.');var now=new Date(),y=now.getFullYear()-d.getFullYear(),m=now.getMonth()-d.getMonth(),day=now.getDate()-d.getDate();
if(day<0){m--;day+=new Date(now.getFullYear(),now.getMonth(),0).getDate()}if(m<0){y--;m+=12}
return 'Age: '+y+' years, '+m+' months, '+day+' days\nTotal days lived: '+Math.floor((now-d)/86400000).toLocaleString()},
datediff:function(){var a=new Date(v('d1')),b=new Date(v('d2'));if(isNaN(a)||isNaN(b))throw new Error('Choose both dates.');var days=Math.round(Math.abs(b-a)/86400000);return days+' days\n'+fmt(days/7)+' weeks\nAbout '+fmt(days/30.44)+' months\nAbout '+fmt(days/365.25)+' years'},
discount:function(){var save=n('price')*n('off')/100;return 'You save: '+fmt(save)+'\nSale price: '+fmt(n('price')-save)},
tip:function(){var tip=n('bill')*n('pct')/100,total=n('bill')+tip;return 'Tip: '+fmt(tip)+'\nTotal: '+fmt(total)+'\nPer person: '+fmt(total/Math.max(1,n('people')))},
average:function(){var a=nums(v('text'));if(!a.length)throw new Error('Enter some numbers.');var mean=a.reduce(function(x,y){return x+y},0)/a.length,s=a.slice().sort(function(x,y){return x-y});
var median=s.length%2?s[(s.length-1)/2]:(s[s.length/2-1]+s[s.length/2])/2;
var freq={},mode=a[0],best=0;a.forEach(function(x){freq[x]=(freq[x]||0)+1;if(freq[x]>best){best=freq[x];mode=x}});
var sd=Math.sqrt(a.reduce(function(x,y){return x+Math.pow(y-mean,2)},0)/a.length);
return 'Count: '+a.length+'\nSum: '+fmt(a.reduce(function(x,y){return x+y},0))+'\nMean: '+fmt(mean)+'\nMedian: '+fmt(median)+'\nMode: '+mode+'\nRange: '+fmt(Math.max.apply(null,a)-Math.min.apply(null,a))+'\nStandard deviation: '+fmt(sd)},
fraction:function(){function parse(s){var p=s.split('/');return p.length===2?parseFloat(p[0])/parseFloat(p[1]):parseFloat(s)}var a=parse(v('a')),b=parse(v('b')),op=v('op'),r=op==='+'?a+b:op==='-'?a-b:op==='*'?a*b:a/b;
function gcd(x,y){return y?gcd(y,x%y):x}var den=1000000,num=Math.round(r*den),g=gcd(Math.abs(num),den);return 'Result: '+fmt(r)+'\nAs fraction: '+(num/g)+'/'+(den/g)},
unit:function(){var val=n('val'),f=v('from'),t=v('to');
var len={km:1000,miles:1609.34,meters:1,feet:0.3048},wt={kg:1,pounds:0.453592},data={mb:1,gb:1024};
if(f==='celsius'||f==='fahrenheit'){var c=f==='celsius'?val:(val-32)*5/9;return fmt(t==='celsius'?c:c*9/5+32)+' '+t}
var table=len[f]?len:wt[f]?wt:data;if(!table[f]||!table[t])throw new Error('Choose units from the same family (length, weight or data).');
return val+' '+f+' = '+fmt(val*table[f]/table[t])+' '+t},
sdt:function(){return 'Speed: '+fmt(n('dist')/n('time'))+' km/h\nAt this speed, 100 km takes '+fmt(100/(n('dist')/n('time')))+' hours'},
fuel:function(){var litres=n('dist')/n('avg');return 'Fuel needed: '+fmt(litres)+' litres\nTotal cost: '+fmt(litres*n('price'))},
electric:function(){var units=n('watts')/1000*n('hours')*n('days');return 'Units used: '+fmt(units)+' kWh\nEstimated cost: '+fmt(units*n('rate'))},
gpa:function(){var a=nums(v('text'));if(!a.length)throw new Error('Enter marks.');var pts=a.map(function(m){return m>=90?4:m>=80?3.7:m>=70?3.3:m>=60?3:m>=50?2.7:m>=40?2:0});
return 'GPA: '+fmt(pts.reduce(function(x,y){return x+y},0)/pts.length)+' / 4.0\nAverage marks: '+fmt(a.reduce(function(x,y){return x+y},0)/a.length)+'%'},
marks:function(){var p=n('got')/n('total')*100,g=p>=90?'A+':p>=80?'A':p>=70?'B':p>=60?'C':p>=50?'D':p>=40?'E':'F';return 'Percentage: '+fmt(p)+'%\nGrade: '+g+'\nMarks lost: '+fmt(n('total')-n('got'))},
roman:function(){var t=v('text').trim().toUpperCase();
if(/^\d+$/.test(t)){var num=+t,table=[[1000,'M'],[900,'CM'],[500,'D'],[400,'CD'],[100,'C'],[90,'XC'],[50,'L'],[40,'XL'],[10,'X'],[9,'IX'],[5,'V'],[4,'IV'],[1,'I']],o='';table.forEach(function(p){while(num>=p[0]){o+=p[1];num-=p[0]}});return o}
var vals={I:1,V:5,X:10,L:50,C:100,D:500,M:1000},r=0;for(var i=0;i<t.length;i++){var cur=vals[t[i]],next=vals[t[i+1]]||0;r+=cur<next?-cur:cur}return String(r)},
numwords:function(){var ones='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(' '),tens='  twenty thirty forty fifty sixty seventy eighty ninety'.split(' ');
function under1000(x){var o='';if(x>=100){o+=ones[Math.floor(x/100)]+' hundred';x%=100;if(x)o+=' '}if(x>=20){o+=tens[Math.floor(x/10)];if(x%10)o+='-'+ones[x%10]}else if(x)o+=ones[x];return o}
var num=Math.floor(Math.abs(n('val')));if(num===0)return 'zero';var scales=['',' thousand',' million',' billion'],parts=[],i=0;
while(num>0){var chunk=num%1000;if(chunk)parts.unshift(under1000(chunk)+scales[i]);num=Math.floor(num/1000);i++}return parts.join(' ')},
prime:function(){var x=Math.floor(n('val'));if(x<2)return x+' is not prime.';var f=[];for(var i=1;i<=x;i++)if(x%i===0)f.push(i);return x+(f.length===2?' is a prime number.':' is not prime.')+'\nFactors: '+f.join(', ')},
loan:function(){var r=n('rate')/1200,m=n('years')*12,p=n('amt')*r/(1-Math.pow(1+r,-m));return 'Monthly payment: '+fmt(p)+'\nTotal paid: '+fmt(p*m)+'\nTotal interest: '+fmt(p*m-n('amt'))},
compound:function(){var a=n('amt')*Math.pow(1+n('rate')/100,n('years'));return 'Final amount: '+fmt(a)+'\nInterest earned: '+fmt(a-n('amt'))},
simpleint:function(){var i=n('amt')*n('rate')*n('years')/100;return 'Interest: '+fmt(i)+'\nFinal amount: '+fmt(n('amt')+i)},
emi:function(){var r=n('rate')/1200,m=n('months'),p=n('amt')*r/(1-Math.pow(1+r,-m));return 'Monthly EMI: '+fmt(p)+'\nTotal interest: '+fmt(p*m-n('amt'))},
salary:function(){return 'Monthly: '+fmt(n('amt')/12)+'\nWeekly: '+fmt(n('amt')/52)+'\nDaily (working days): '+fmt(n('amt')/260)+'\nHourly (40h week): '+fmt(n('amt')/2080)},
margin:function(){var profit=n('price')-n('cost');return 'Profit: '+fmt(profit)+'\nMargin: '+fmt(profit/n('price')*100)+'%\nMarkup: '+fmt(profit/n('cost')*100)+'%'},
vat:function(){var tax=n('amt')*n('rate')/100;return 'Adding tax: '+fmt(n('amt')+tax)+' (tax '+fmt(tax)+')\nRemoving tax: '+fmt(n('amt')/(1+n('rate')/100))+' (tax '+fmt(n('amt')-n('amt')/(1+n('rate')/100))+')'},
savings:function(){var need=Math.max(0,n('goal')-n('have'));return 'Still needed: '+fmt(need)+'\nSave per month: '+fmt(need/Math.max(1,n('months')))+'\nSave per week: '+fmt(need/Math.max(1,n('months'))/4.33)},
bmi:function(){var m=n('cm')/100,b=n('kg')/(m*m),cat=b<18.5?'Underweight':b<25?'Healthy':b<30?'Overweight':'Obese';
return 'BMI: '+fmt(b)+' ('+cat+')\nHealthy weight range: '+fmt(18.5*m*m)+' – '+fmt(24.9*m*m)+' kg'},
bmr:function(){var base=10*n('kg')+6.25*n('cm')-5*n('age')+(v('sex')==='male'?5:-161);return 'BMR: '+fmt(base)+' calories/day\nLight activity: '+fmt(base*1.375)+'\nModerate activity: '+fmt(base*1.55)+'\nActive: '+fmt(base*1.725)},
idealweight:function(){var m=n('cm')/100;return 'Healthy range: '+fmt(18.5*m*m)+' – '+fmt(24.9*m*m)+' kg\nMidpoint: '+fmt(21.7*m*m)+' kg'},
water:function(){return 'Drink about '+fmt(n('kg')*0.033)+' litres per day ('+Math.round(n('kg')*0.033/0.25)+' glasses). More in hot weather or exercise.'},
calburn:function(){var met={walking:3.5,running:9.8,cycling:7.5,swimming:8,gym:6}[v('act')];return 'About '+fmt(met*n('kg')*n('mins')/60)+' calories burned.'},
hrzones:function(){var max=220-n('age');return 'Max heart rate: '+max+' bpm\nZone 1 (50-60%): '+Math.round(max*.5)+'–'+Math.round(max*.6)+'\nZone 2 (60-70%): '+Math.round(max*.6)+'–'+Math.round(max*.7)+'\nZone 3 (70-80%): '+Math.round(max*.7)+'–'+Math.round(max*.8)+'\nZone 4 (80-90%): '+Math.round(max*.8)+'–'+Math.round(max*.9)+'\nZone 5 (90-100%): '+Math.round(max*.9)+'–'+max},
bodyfat:function(){var m=n('cm')/100,bmi=n('kg')/(m*m),bf=1.2*bmi+0.23*n('age')-(v('sex')==='male'?16.2:5.4);return 'Estimated body fat: '+fmt(bf)+'%\nThis is a rough estimate, not a medical measurement.'},
duedate:function(){var d=new Date(v('d1'));if(isNaN(d))throw new Error('Choose the date.');d.setDate(d.getDate()+280);return 'Estimated due date: '+d.toDateString()},
randnum:function(){var o=[];for(var i=0;i<Math.min(500,n('count'));i++)o.push(rand(n('min'),n('max')));return o.join(', ')},
dice:function(){var o=[],sum=0;for(var i=0;i<n('count');i++){var r=rand(1,n('sides'));o.push(r);sum+=r}return 'Rolled: '+o.join(', ')+'\nTotal: '+sum},
coin:function(){var o=[];for(var i=0;i<Math.min(100,n('count'));i++)o.push(Math.random()<.5?'Heads':'Tails');return o.join(', ')},
picker:function(){var names=lines(v('text')).filter(function(x){return x.trim()});return 'Winner(s):\n'+shuffle(names).slice(0,Math.max(1,n('count'))).join('\n')},
teams:function(){var names=shuffle(lines(v('text')).filter(function(x){return x.trim()})),t=Math.max(1,n('count')),teams=Array.from({length:t},function(){return[]});
names.forEach(function(name,i){teams[i%t].push(name)});return teams.map(function(team,i){return 'Team '+(i+1)+': '+team.join(', ')}).join('\n')},
randcolor:function(){var o=[];for(var i=0;i<Math.min(50,n('count'));i++){var hex='#'+Math.floor(Math.random()*16777215).toString(16).padStart(6,'0').toUpperCase();o.push(hex)}return o.join('\n')},
gradient:function(){var css='background: linear-gradient('+n('angle')+'deg, '+v('c1')+', '+v('c2')+');';var d=document.createElement('div');d.innerHTML='<div style="height:130px;border-radius:12px;background:linear-gradient('+n('angle')+'deg,'+v('c1')+','+v('c2')+');margin-bottom:12px"></div>';d.appendChild(document.createTextNode(css));return d},
username:function(){var base=v('text').toLowerCase().replace(/[^a-z0-9]/g,''),suf=['official','hub','zone','daily','pro','x','pk','world','studio','editz'],o=[];
for(var i=0;i<n('count');i++)o.push(base+pick(suf)+rand(1,999));return o.join('\n')},
bizname:function(){var k=v('text'),pre=['Nova','Prime','Blue','Swift','Bright','True','Next','Pure'],suf=['Labs','Works','Hub','Studio','Systems','Group','Point','Nest'],o=[];
for(var i=0;i<n('count');i++)o.push(pick(pre)+' '+k.charAt(0).toUpperCase()+k.slice(1)+' '+pick(suf));return o.join('\n')},
hashtag:function(){return v('text').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean).map(function(w){return '#'+w}).join(' ')},
qr:async function(){var text=v('text');if(!text)throw new Error('Enter text or a link.');
var res=await fetch('/api/tools?mode=hub&path='+encodeURIComponent('/api/qr')+'&text='+encodeURIComponent(text));
if(!res.ok)throw new Error('QR generation failed, try again.');
var blob=await res.blob(),url=URL.createObjectURL(blob),img=document.createElement('img');img.alt='QR code';img.width=280;img.height=280;img.src=url;
var d=document.createElement('div');d.appendChild(img);var a=document.createElement('a');a.href=url;a.download='qr-code.png';a.textContent='Download QR code';a.style.cssText='display:inline-block;margin-top:10px;color:#6D28D9;font-weight:800';d.appendChild(document.createElement('br'));d.appendChild(a);return d},
barcode:function(){var patterns={'0':'101001101101','1':'110100101011','2':'101100101011','3':'110110010101','4':'101001101011','5':'110100110101','6':'101100110101','7':'101001011011','8':'110100101101','9':'101100101101','A':'110101001011','B':'101101001011','C':'110110100101','D':'101011001011','E':'110101100101','F':'101101100101','G':'101010011011','H':'110101001101','I':'101101001101','J':'101011001101','K':'110101010011','L':'101101010011','M':'110110101001','N':'101011010011','O':'110101101001','P':'101101101001','Q':'101010110011','R':'110101011001','S':'101101011001','T':'101011011001','U':'110010101011','V':'100110101011','W':'110011010101','X':'100101101011','Y':'110010110101','Z':'100110110101','-':'100101011011','.':'110010101101',' ':'100110101101','*':'100101101101'};
var text='*'+v('text').toUpperCase().replace(/[^A-Z0-9\-. ]/g,'')+'*',bits=text.split('').map(function(c){return patterns[c]||patterns[' ']}).join('0');
var c=document.createElement('canvas');c.width=bits.length*3+40;c.height=150;var x=c.getContext('2d');x.fillStyle='#fff';x.fillRect(0,0,c.width,c.height);x.fillStyle='#000';
bits.split('').forEach(function(b,i){if(b==='1')x.fillRect(20+i*3,15,3,100)});x.font='20px monospace';x.textAlign='center';x.fillText(v('text').toUpperCase(),c.width/2,140);return canvasOut(c,'barcode.png')},
stopwatch:function(){var d=document.createElement('div');d.innerHTML='<div style="font-size:42px;font-weight:800;text-align:center" id="swt">00:00.0</div><div style="text-align:center;margin-top:12px"><button id="sws" style="padding:10px 18px;border:0;border-radius:10px;background:#6D28D9;color:#fff;font-weight:800;cursor:pointer">Start / Pause</button> <button id="swr" style="padding:10px 18px;border:1px solid #E9E7F2;border-radius:10px;background:#fff;font-weight:800;cursor:pointer">Reset</button></div>';
var start=0,elapsed=0,timer=null;
setTimeout(function(){var t=d.querySelector('#swt');d.querySelector('#sws').onclick=function(){if(timer){clearInterval(timer);timer=null;elapsed+=Date.now()-start}else{start=Date.now();timer=setInterval(function(){var ms=elapsed+Date.now()-start,s=Math.floor(ms/1000);t.textContent=String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')+'.'+Math.floor(ms%1000/100)},50)}};
d.querySelector('#swr').onclick=function(){clearInterval(timer);timer=null;elapsed=0;t.textContent='00:00.0'}},0);return d},
countdown:function(){var target=new Date(v('when'));if(isNaN(target))throw new Error('Choose a date and time.');
var d=document.createElement('div');function tick(){var diff=target-Date.now();if(diff<0){d.textContent='That time has passed.';return}
var days=Math.floor(diff/86400000),h=Math.floor(diff/3600000)%24,m=Math.floor(diff/60000)%60,s=Math.floor(diff/1000)%60;
d.textContent=days+' days, '+h+' hours, '+m+' minutes, '+s+' seconds to go.'}tick();setInterval(tick,1000);return d},
imgresize:async function(){var o=await imgCanvas(),w=n('w')||o.img.width,h=n('h')||Math.round(o.img.height*w/o.img.width);var c=document.createElement('canvas');c.width=w;c.height=h;c.getContext('2d').drawImage(o.img,0,0,w,h);return canvasOut(c,'resized.png')},
imgcompress:async function(){var o=await imgCanvas(),c=document.createElement('canvas');c.width=o.img.width;c.height=o.img.height;c.getContext('2d').drawImage(o.img,0,0);
var url=c.toDataURL('image/jpeg',Math.min(100,Math.max(5,n('q')))/100),d=document.createElement('div'),img=document.createElement('img');img.src=url;d.appendChild(img);
var a=document.createElement('a');a.href=url;a.download='compressed.jpg';a.textContent='Download compressed image';a.style.cssText='display:inline-block;margin-top:10px;color:#6D28D9;font-weight:800';d.appendChild(document.createElement('br'));d.appendChild(a);
d.appendChild(document.createTextNode('\nOriginal: '+Math.round(o.f.size/1024)+' KB · New: about '+Math.round(url.length*3/4/1024)+' KB'));return d},
imgconvert:async function(){var o=await imgCanvas(),c=document.createElement('canvas');c.width=o.img.width;c.height=o.img.height;var x=c.getContext('2d');if(v('fmt')==='jpeg'){x.fillStyle='#fff';x.fillRect(0,0,c.width,c.height)}x.drawImage(o.img,0,0);
var url=c.toDataURL('image/'+v('fmt'),0.92),d=document.createElement('div'),img=document.createElement('img');img.src=url;d.appendChild(img);
var a=document.createElement('a');a.href=url;a.download='converted.'+(v('fmt')==='jpeg'?'jpg':v('fmt'));a.textContent='Download converted image';a.style.cssText='display:inline-block;margin-top:10px;color:#6D28D9;font-weight:800';d.appendChild(document.createElement('br'));d.appendChild(a);return d},
imgb64:async function(){return await readFile(needFile(),'data')},
b64img:function(){var t=v('text').trim();if(!t)throw new Error('Paste a Base64 string.');var img=document.createElement('img');img.src=t.startsWith('data:')?t:'data:image/png;base64,'+t;img.alt='Decoded image';return img},
palette:async function(){var o=await imgCanvas(),c=document.createElement('canvas');c.width=60;c.height=60;var x=c.getContext('2d');x.drawImage(o.img,0,0,60,60);
var data=x.getImageData(0,0,60,60).data,counts={};
for(var i=0;i<data.length;i+=16){var r=Math.round(data[i]/32)*32,g=Math.round(data[i+1]/32)*32,b=Math.round(data[i+2]/32)*32;var hex='#'+[r,g,b].map(function(z){return Math.min(255,z).toString(16).padStart(2,'0')}).join('').toUpperCase();counts[hex]=(counts[hex]||0)+1}
var top=Object.keys(counts).sort(function(a,b){return counts[b]-counts[a]}).slice(0,8),d=document.createElement('div');
d.innerHTML=top.map(function(hex){return '<span style="display:inline-block;width:64px;height:64px;border-radius:12px;margin:4px;background:'+hex+';border:1px solid #E9E7F2" title="'+hex+'"></span>'}).join('');
d.appendChild(document.createTextNode('\n'+top.join('\n')));return d},
imginfo:async function(){var o=await imgCanvas();return 'Name: '+o.f.name+'\nType: '+o.f.type+'\nSize: '+Math.round(o.f.size/1024)+' KB\nDimensions: '+o.img.width+' × '+o.img.height+' px\nAspect ratio: '+fmt(o.img.width/o.img.height)},
favicon:async function(){var o=await imgCanvas(),d=document.createElement('div');[16,32,48,180,192,512].forEach(function(size){var c=document.createElement('canvas');c.width=size;c.height=size;c.getContext('2d').drawImage(o.img,0,0,size,size);
var a=document.createElement('a');a.href=c.toDataURL('image/png');a.download='favicon-'+size+'x'+size+'.png';a.textContent=size+'×'+size;a.style.cssText='display:inline-block;margin:5px;color:#6D28D9;font-weight:800';d.appendChild(a)});return d},
filehash:async function(){var f=needFile(),buf=await readFile(f,'buf'),h=await crypto.subtle.digest('SHA-256',buf);
return f.name+'\nSize: '+f.size.toLocaleString()+' bytes\nSHA-256:\n'+Array.from(new Uint8Array(h)).map(function(b){return b.toString(16).padStart(2,'0')}).join('')},
fileb64:async function(){return await readFile(needFile(),'data')},
filetext:async function(){var f=needFile(),t=await readFile(f,'text');return f.name+'\nCharacters: '+t.length+'\nWords: '+(t.trim()?t.trim().split(/\s+/).length:0)+'\nLines: '+lines(t).length},
csvview:async function(){var t=await readFile(needFile(),'text'),rows=lines(t).filter(Boolean).slice(0,100).map(function(r){return r.split(',')});
var table=document.createElement('table');rows.forEach(function(r,i){var tr=document.createElement('tr');r.forEach(function(c){var cell=document.createElement(i?'td':'th');cell.textContent=c;tr.appendChild(cell)});table.appendChild(tr)});return table},
jsonfile:async function(){var t=await readFile(needFile(),'text');return JSON.stringify(JSON.parse(t),null,2)},
filesize:function(){var units={bytes:1,kb:1024,mb:1048576,gb:1073741824,tb:1099511627776},bytes=n('val')*units[v('from')];
return Object.keys(units).map(function(u){return u.toUpperCase()+': '+fmt(bytes/units[u])}).join('\n')},
urlparse:function(){var u=new URL(v('text'));return 'Protocol: '+u.protocol+'\nHost: '+u.host+'\nPath: '+u.pathname+'\nQuery: '+(u.search||'(none)')+'\nHash: '+(u.hash||'(none)')},
urlclean:function(){var u=new URL(v('text')),drop=['utm_source','utm_medium','utm_campaign','utm_term','utm_content','fbclid','gclid','ref','mc_cid','mc_eid'];
drop.forEach(function(k){u.searchParams.delete(k)});return u.toString()},
metatag:function(){return '<title>'+esc(v('title'))+'</title>\n<meta name="description" content="'+esc(v('desc'))+'">\n<link rel="canonical" href="'+esc(v('url'))+'">\n<meta property="og:title" content="'+esc(v('title'))+'">\n<meta property="og:description" content="'+esc(v('desc'))+'">\n<meta property="og:url" content="'+esc(v('url'))+'">\n<meta name="twitter:card" content="summary_large_image">'},
robots:function(){return 'User-agent: *\nAllow: /\n'+(v('text')?'\nSitemap: '+v('text'):'')},
sitemap:function(){return (v('text').match(/<loc>(.*?)<\/loc>/g)||[]).map(function(x){return x.replace(/<\/?loc>/g,'')}).join('\n')||'No URLs found. Paste sitemap XML.'},
density:function(){var words=v('text').toLowerCase().match(/[a-z][a-z'-]+/g)||[],counts={};words.forEach(function(w){counts[w]=(counts[w]||0)+1});
return Object.keys(counts).sort(function(a,b){return counts[b]-counts[a]}).slice(0,20).map(function(w){return w+': '+counts[w]+' ('+fmt(counts[w]/words.length*100)+'%)'}).join('\n')},
readability:function(){var t=v('text'),words=t.trim()?t.trim().split(/\s+/).length:0,sents=Math.max(1,(t.match(/[.!?]+/g)||[]).length);
var syll=0;t.toLowerCase().split(/\s+/).forEach(function(w){syll+=Math.max(1,(w.match(/[aeiouy]+/g)||[]).length)});
var score=206.835-1.015*(words/sents)-84.6*(syll/Math.max(1,words));
return 'Reading ease: '+fmt(score)+' / 100\n'+(score>=70?'Easy to read.':score>=50?'Fairly readable.':'Hard — try shorter sentences.')+'\nWords: '+words+' · Sentences: '+sents},
screeninfo:function(){return 'Screen: '+screen.width+' × '+screen.height+'\nWindow: '+innerWidth+' × '+innerHeight+'\nPixel ratio: '+devicePixelRatio+'\nLanguage: '+navigator.language+'\nOnline: '+(navigator.onLine?'Yes':'No')+'\nBrowser: '+navigator.userAgent},
ipcheck:function(){var t=v('text').trim(),v4=/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(t);
if(v4&&v4.slice(1).every(function(x){return +x<=255}))return t+' is a valid IPv4 address.\nType: '+(/^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(t)?'Private':'Public');
if(/^[0-9a-f:]+$/i.test(t)&&t.indexOf(':')>-1)return t+' looks like an IPv6 address.';
return t+' is not a valid IP address.'},
subnet:function(){var m=v('text').trim().match(/^(\d+)\.(\d+)\.(\d+)\.(\d+)\/(\d+)$/);if(!m)throw new Error('Use format like 192.168.1.10/24');
var ip=(+m[1]<<24)|(+m[2]<<16)|(+m[3]<<8)|(+m[4]),cidr=+m[5],mask=cidr===0?0:(0xffffffff<<(32-cidr))>>>0;
function str(x){return [(x>>>24)&255,(x>>>16)&255,(x>>>8)&255,x&255].join('.')}
var net=(ip&mask)>>>0,bcast=(net|(~mask>>>0))>>>0,hosts=cidr>=31?0:Math.pow(2,32-cidr)-2;
return 'Network: '+str(net)+'\nBroadcast: '+str(bcast)+'\nNetmask: '+str(mask)+'\nUsable hosts: '+hosts.toLocaleString()+(hosts?'\nFirst host: '+str(net+1)+'\nLast host: '+str(bcast-1):'')},
worldclock:function(){var cities=['Asia/Karachi','Asia/Dubai','Asia/Kolkata','Europe/London','Europe/Paris','America/New_York','America/Los_Angeles','Asia/Tokyo','Australia/Sydney'];
return cities.map(function(z){return z.replace('_',' ')+': '+new Date().toLocaleString('en-GB',{timeZone:z,hour:'2-digit',minute:'2-digit',day:'2-digit',month:'short'})}).join('\n')},
tzconvert:function(){var d=new Date(v('when'));if(isNaN(d))throw new Error('Choose a date and time.');
return v('from')+': '+d.toLocaleString('en-GB',{timeZone:v('from')})+'\n'+v('to')+': '+d.toLocaleString('en-GB',{timeZone:v('to')})+'\n\nNote: the picked time is read in your device time zone.'},
daysuntil:function(){var d=new Date(v('d1'));if(isNaN(d))throw new Error('Choose a date.');var days=Math.ceil((d-new Date())/86400000);return days>=0?days+' days to go.':Math.abs(days)+' days ago.'},
adddays:function(){var d=new Date(v('d1'));if(isNaN(d))throw new Error('Choose a start date.');d.setDate(d.getDate()+n('days'));return d.toDateString()},
weeknum:function(){var d=new Date(v('d1'));if(isNaN(d))throw new Error('Choose a date.');var date=new Date(Date.UTC(d.getFullYear(),d.getMonth(),d.getDate()));var day=date.getUTCDay()||7;date.setUTCDate(date.getUTCDate()+4-day);
var yearStart=new Date(Date.UTC(date.getUTCFullYear(),0,1));return 'ISO week '+Math.ceil(((date-yearStart)/86400000+1)/7)+' of '+date.getUTCFullYear()},
duration:function(){var a=v('t1').split(':'),b=v('t2').split(':'),mins=(+b[0]*60+ +b[1])-(+a[0]*60+ +a[1]);if(mins<0)mins+=1440;return Math.floor(mins/60)+' hours '+mins%60+' minutes ('+mins+' minutes total)'}
};
document.getElementById('run').onclick=async function(){
 var btn=this;btn.disabled=true;btn.textContent='Working...';
 try{var fn=E[panel.dataset.engine];if(!fn)throw new Error('Tool unavailable.');show(await fn())}
 catch(e){err(e.message||'Something went wrong. Check your input.')}
 btn.disabled=false;btn.textContent='Run Tool';
};
document.getElementById('copy').onclick=function(){navigator.clipboard&&navigator.clipboard.writeText(out.innerText);this.textContent='Copied';var b=this;setTimeout(function(){b.textContent='Copy'},1400)};
document.getElementById('download').onclick=function(){var a=document.createElement('a');a.href=URL.createObjectURL(new Blob([out.innerText],{type:'text/plain'}));a.download='hamzaeditz-result.txt';a.click();setTimeout(function(){URL.revokeObjectURL(a.href)},2000)};
})();
