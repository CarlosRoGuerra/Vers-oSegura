document.addEventListener('DOMContentLoaded', () => {
  const err     = document.getElementById('err');
  const imgQR   = document.getElementById('qr');
  const inpSec  = document.getElementById('secret');
  const inpURI  = document.getElementById('uri');
  const inpOTP  = document.getElementById('otp');
  const btnEn   = document.getElementById('enable');

  // Garantir que os elementos existem
  if (!err || !imgQR || !inpSec || !inpURI || !inpOTP || !btnEn) {
    console.error('2FA: elementos do DOM não encontrados. Verifique IDs.');
    return;
  }

  let secret = '';

  async function setup() {
    try {
      const r = await fetch('/api/admin/2fa/setup', { credentials: 'include' });
      if (r.status === 401) { location.href = '/admin/login'; return; }
      const j = await r.json();
      if (!j.ok) { err.textContent = 'Falha ao gerar secret.'; return; }
      secret = j.secret;

      // Preenche campos (inputs => .value)
      inpSec.value = secret;
      inpURI.value = j.otpauth_uri || '';

      // QR via serviço simples
      const otpauth = encodeURIComponent(j.otpauth_uri || '');
      imgQR.src = `https://api.qrserver.com/v1/create-qr-code/?size=220x220&data=${otpauth}`;
    } catch (e) {
      err.textContent = 'Erro ao preparar 2FA.';
    }
  }

  btnEn.addEventListener('click', async () => {
    err.textContent = '';
    const otp = (inpOTP.value || '').trim();
    if (!otp) { err.textContent = 'Informe o código de 6 dígitos.'; return; }

    try {
      const r = await fetch('/api/admin/2fa/enable', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ otp, secret })
      });

      if (!r.ok) {
        const j = await r.json().catch(() => ({}));
        err.textContent = j.detail || 'OTP inválido.';
        return;
      }

      // OK -> painel
      location.href = '/admin';
    } catch (e) {
      err.textContent = 'Erro ao ativar 2FA.';
    }
  });

  setup();
});
