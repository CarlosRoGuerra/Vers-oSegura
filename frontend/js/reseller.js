const fmtBRL = n=>Number(n).toLocaleString('pt-BR',{style:'currency',currency:'BRL'});

document.getElementById('logout').onclick = async ()=>{ await fetch('/api/reseller/logout',{method:'POST'}); location.href='/reseller/login'; };

async function loadSummary(){
  const r = await fetch('/api/reseller/summary');
  if(!r.ok){ location.href='/reseller/login'; return; }
  const j = await r.json();
  document.getElementById('rvName').textContent = j.reseller.name;
  document.getElementById('rvCode').textContent = j.reseller.code;
  document.getElementById('lastMonth').textContent = fmtBRL(j.summary.last_month);
  document.getElementById('totOrders').textContent = j.summary.total_orders;
  document.getElementById('rvLink').textContent = j.link || (location.origin + '/?ref=' + j.reseller.code);
  document.getElementById('copyLink').onclick = async ()=>{
    await navigator.clipboard.writeText(document.getElementById('rvLink').textContent);
    alert('Link copiado!');
  };
}

async function loadCommissions(){
  const p = new URLSearchParams();
  if(dFrom.value) p.set('date_from', dFrom.value);
  if(dTo.value)   p.set('date_to', dTo.value);
  const r = await fetch('/api/reseller/commissions?'+p.toString());
  const j = await r.json();
  const items = j.items || [];
  empty.classList.toggle('hidden', items.length>0);
  rows.innerHTML = items.map(c=>`
    <div class="flex items-center justify-between bg-black/30 border border-amber-700/30 rounded px-3 py-2">
      <div>
        <div class="font-mono">#${c.order_id}</div>
        <div class="text-amber-300 text-xs">Criado: ${c.created_at?.slice(0,19).replace('T',' ')}</div>
      </div>
      <div class="text-right">
        <div class="font-semibold">${fmtBRL(c.amount)}</div>
        <div class="text-xs text-amber-300">${c.percent.toFixed(2)}%</div>
      </div>
    </div>
  `).join('');
}
document.getElementById('btnFilter').onclick = loadCommissions;

(async function init(){
  await loadSummary();
  await loadCommissions();
})();