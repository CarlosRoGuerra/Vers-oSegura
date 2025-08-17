  const email  = document.getElementById('email');
  const pass   = document.getElementById('password');
  const otp    = document.getElementById('otp');       // input OTP
  const otpRow = document.getElementById('otp-row');   // linha do OTP (começa hidden)
  const btn    = document.getElementById('login');
  const err    = document.getElementById('err');

async function doLogin() {
  err.textContent = '';
  btn.disabled = true;

  try {
    const r = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',            // <— importante!
      body: JSON.stringify({
        email: email.value.trim(),
        password: pass.value,
        otp: (otp.value || null)
      })
    });

    let j = {};
    try { j = await r.json(); } catch (_) {}

    if (r.status === 401 && j.otp_required) {
      otpRow?.classList.remove('hidden');
      err.textContent = 'Informe o código OTP do seu app autenticador.';
      return;
    }

    if (!r.ok) {
      err.textContent = j.detail || `Login inválido (HTTP ${r.status})`;
      return;
    }

    if (j.twofa_enroll_required) {
      location.href = '/admin/2fa-enroll';
      return;
    }

    location.href = '/admin';
  } catch (e) {
    console.error('Falha no fetch /api/auth/login:', e);   // <— veja o erro exato
    err.textContent = 'Erro de rede ao entrar. Tente novamente.';
  } finally {
    btn.disabled = false;
  }
}