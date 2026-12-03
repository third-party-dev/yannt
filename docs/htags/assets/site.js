(function(){
  var root=document.documentElement, R=window.XROOT||"";
  // theme toggle
  var btn=document.getElementById("xtheme");
  btn.onclick=function(){var t=root.getAttribute("data-theme")==="dark"?"light":"dark";
    root.setAttribute("data-theme",t);try{localStorage.setItem("xtheme",t)}catch(e){}};
  document.getElementById("xhome").href=R+"mains.html";
  // search: entries are [kind, name, path, url]
  var S=window.XINDEX||[], inp=document.getElementById("xsearch"), ul=document.getElementById("xresults"), sel=-1, cur=[];
  var KIND={d:"def",f:"file"};
  function esc(s){return s.replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
  function score(e,q){var n=e[1].toLowerCase(),i=n.indexOf(q);if(i<0){var p=e[2].toLowerCase().indexOf(q);return p<0?-1:200+p}
    return (n===q?0:i===0?10:50)+i+(e[0]==="f"?5:0)+n.length/100}
  function hl(s,q){var i=s.toLowerCase().indexOf(q);return i<0?esc(s):esc(s.slice(0,i))+"<mark>"+esc(s.substr(i,q.length))+"</mark>"+esc(s.slice(i+q.length))}
  function render(){
    ul.innerHTML="";sel=-1;
    var q=inp.value.trim().toLowerCase();
    if(!q){ul.hidden=true;return}
    var r=[];for(var i=0;i<S.length;i++){var s=score(S[i],q);if(s>=0)r.push([s,S[i]])}
    r.sort(function(a,b){return a[0]-b[0]});
    cur=r.slice(0,60).map(function(x){return x[1]});
    cur.forEach(function(e,idx){var li=document.createElement("li");
      li.innerHTML='<span class="k">'+KIND[e[0]]+'</span><span class="n">'+hl(e[1],q)+'</span><span class="p">'+esc(e[2])+'</span>';
      li.onmousedown=function(ev){ev.preventDefault();go(idx)};ul.appendChild(li)});
    if(r.length>60){var m=document.createElement("li");m.className="more";m.textContent=(r.length-60)+" more… refine your query";ul.appendChild(m)}
    if(!r.length){var m2=document.createElement("li");m2.className="more";m2.textContent="No matches";ul.appendChild(m2)}
    ul.hidden=false;
  }
  function go(i){var e=cur[i];if(e)location.href=R+e[3]}
  function mark(){var items=ul.querySelectorAll("li:not(.more)");items.forEach(function(li,i){li.classList.toggle("sel",i===sel)});
    if(items[sel])items[sel].scrollIntoView({block:"nearest"})}
  inp.addEventListener("input",render);
  inp.addEventListener("focus",render);
  inp.addEventListener("blur",function(){setTimeout(function(){ul.hidden=true},100)});
  inp.addEventListener("keydown",function(ev){
    if(ev.key==="ArrowDown"){sel=Math.min(sel+1,cur.length-1);mark();ev.preventDefault()}
    else if(ev.key==="ArrowUp"){sel=Math.max(sel-1,0);mark();ev.preventDefault()}
    else if(ev.key==="Enter"){go(sel<0?0:sel)}
    else if(ev.key==="Escape"){inp.blur()}});
  document.addEventListener("keydown",function(ev){
    if((ev.key==="/"||(ev.key==="k"&&(ev.ctrlKey||ev.metaKey)))&&document.activeElement!==inp){ev.preventDefault();inp.focus();inp.select()}});
})();
