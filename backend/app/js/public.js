    const usp = new URLSearchParams(location.search);
    const ref = (usp.get('ref') || '').toUpperCase();
    if (ref) localStorage.setItem('refCode', ref);

    let validatedUser = null; let PACKS = [];
    const cardsDiv = document.getElementById('cards');
    const validateError = document.getElementById('validateError');

    function renderCards() {
      cardsDiv.innerHTML = '';
      PACKS.forEach(p => {
        const cents = (p.price / p.coins * 100).toFixed(4);
        const disabled = !validatedUser;
        const card = document.createElement('div');
        card.className = 'rounded-2xl border border-purple-700/60 bg-purple-950/60 p-5 flex flex-col';
        card.innerHTML = `
          <div class="text-sm text-purple-300">${Number(p.coins).toLocaleString('pt-BR')} Moedas</div>
          <div class="text-3xl font-extrabold my-1">${Number(p.coins).toLocaleString('pt-BR')}</div>
          <div class="text-lg font-semibold">R$ ${Number(p.price).toLocaleString('pt-BR', {minimumFractionDigits: 2})}</div>
          <div class="text-xs text-purple-400 mt-1">${cents} centavos por moeda</div>
          <button class="btnbuy mt-4 rounded-xl font-semibold py-2 ${disabled?'bg-gray-600 cursor-not-allowed':'bg-yellow-400 text-black hover:brightness-110'}">
            ${disabled?'Valide seu ID para comprar':'Comprar Agora'}
          </button>
        `;
        const btn = card.querySelector('.btnbuy');
        if (!disabled) btn.onclick = () => createOrder(p.id);
        cardsDiv.appendChild(card);
      });
    }

    async function loadPackages(){ const r = await fetch('/api/packages'); PACKS = (await r.json()).packages || []; renderCards(); }
    loadPackages();

    async function validateKako() {
      validateError.classList.add('hidden');
      const kakoId = document.getElementById('kakoId').value.trim();
      if (!kakoId) { validateError.textContent = 'Informe seu Kako ID'; validateError.classList.remove('hidden'); return; }
      const res = await fetch('/api/validate-kako-id', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({kakoId}) });
      const data = await res.json();
      if (!data.ok) { validateError.textContent = data.error || 'Falha ao validar ID'; validateError.classList.remove('hidden'); return; }
      validatedUser = { kakoId, ...data.data };
      document.getElementById('userInfo').classList.remove('hidden');
      document.getElementById('nickname').textContent = data.data.nickname || '(Sem nome)';
      document.getElementById('avatar').src = data.data.avatar || 'https://placehold.co/80x80?text=?';
      renderCards();
    }
    document.getElementById('btnValidate').onclick = validateKako;

    async function createOrder(packageId) {
      const res = await fetch('/api/create-order', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({kakoId: validatedUser.kakoId, packageId, resellerCode: localStorage.getItem('refCode') || null}) });
      const data = await res.json();
      if (!data.ok) { alert('Erro ao criar pedido: ' + (data.detail || data.error || '')); return; }
      const html = `
        <div id="modal" class="fixed inset-0 bg-black/60 flex items-center justify-center p-4">
          <div class="max-w-3xl w-full bg-purple-950 border border-purple-700 rounded-2xl p-6">
            <div class="flex items-center justify-between mb-3"><h3 class="text-xl font-semibold">Pagamento PIX</h3><button onclick="document.getElementById('modal').remove()" class="text-purple-300 hover:text-white">Fechar</button></div>
            <div class="text-purple-200 mb-2">Valor: R$ ${data.price}</div>
            <div class="flex flex-col md:flex-row gap-6 items-start">
              <img src="${data.imagemQrcode}" class="w-64 border border-purple-700 rounded-xl" />
              <div class="flex-1">
                <div class="text-sm text-purple-300 mb-2">Copie e cole no seu banco:</div>
                <textarea class="w-full bg-purple-900/60 border border-purple-700 rounded-xl p-3 h-40">${data.qrcode}</textarea>
                <div class="mt-3 text-purple-200">Após pagar, aguarde a confirmação automática.</div>
              </div>
            </div>
          </div>
        </div>`; document.body.insertAdjacentHTML('beforeend', html);
    }