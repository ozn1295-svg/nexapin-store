window.NexaApp = {
  token: localStorage.getItem('nexapin_token') || null,
  user: null,
  config: null,
  cart: JSON.parse(localStorage.getItem('nexapin_cart') || '[]'),
  coupon: null,
  authMode: 'login',
  onReadyCallbacks: []
};

async function api(url, opts = {}) {
  const headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
  if (NexaApp.token) headers['Authorization'] = `Bearer ${NexaApp.token}`;
  const res = await fetch(url, { ...opts, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'Bir hata oluştu');
  return data;
}

function showToast(msg, type = 'info') {
  let el = document.getElementById('toast');
  if (!el) return;
  el.textContent = msg;
  el.className = `fixed bottom-5 right-5 z-50 px-4 py-3 rounded-xl shadow-2xl text-sm font-medium border ${
    type === 'error' ? 'bg-rose-950/95 text-rose-200 border-rose-500/40' :
    type === 'success' ? 'bg-emerald-950/95 text-emerald-200 border-emerald-500/40' :
    'bg-slate-900/95 text-slate-100 border-white/15'
  }`;
  el.classList.remove('hidden');
  setTimeout(() => el.classList.add('hidden'), 3500);
}

function copyText(txt) {
  navigator.clipboard.writeText(txt);
  showToast('Panoya kopyalandı!', 'success');
}

function injectShell() {
  const path = window.location.pathname;
  const navLink = (href, label, icon) => {
    const active = path === href || (href !== '/' && path.startsWith(href));
    return `<a href="${href}" class="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-sm font-medium transition ${
      active ? 'bg-violet-600/20 text-violet-300 border border-violet-500/30' : 'text-slate-300 hover:bg-slate-800/80'
    }"><i data-lucide="${icon}" class="w-4 h-4"></i><span>${label}</span></a>`;
  };

  const headerHtml = `
    <div id="announcementBar" class="bg-gradient-to-r from-violet-600 via-indigo-600 to-cyan-600 text-white text-xs sm:text-sm py-2 px-4 text-center font-medium">
      Yükleniyor...
    </div>
    <header class="sticky top-0 z-40 glass border-b border-white/10">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
        <a href="/" class="flex items-center gap-2.5 shrink-0">
          <div class="w-9 h-9 rounded-xl bg-gradient-to-br from-violet-500 to-cyan-500 flex items-center justify-center shadow-lg shadow-violet-500/25">
            <i data-lucide="zap" class="w-5 h-5 text-white"></i>
          </div>
          <div>
            <span id="navSiteName" class="text-lg font-extrabold tracking-tight text-white">NexaPin</span>
            <span class="hidden sm:inline-block ml-1.5 text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full bg-violet-500/20 text-violet-300 border border-violet-500/30">Oto Teslimat</span>
          </div>
        </a>

        <nav class="hidden lg:flex items-center gap-1">
          ${navLink('/', 'Mağaza', 'store')}
          ${navLink('/siparislerim', 'Siparişlerim', 'package')}
          ${navLink('/cuzdan', 'Cüzdan', 'wallet')}
          ${navLink('/blog', 'Blog', 'newspaper')}
          ${navLink('/destek', 'Destek', 'life-buoy')}
          ${navLink('/sss', 'Nasıl Çalışır?', 'help-circle')}
        </nav>

        <div class="flex items-center gap-2 sm:gap-3">
          <button onclick="openCart()" class="relative p-2.5 rounded-xl bg-slate-800/80 hover:bg-slate-700/80 border border-white/10 transition">
            <i data-lucide="shopping-cart" class="w-5 h-5 text-slate-200"></i>
            <span id="cartCount" class="absolute -top-1.5 -right-1.5 bg-violet-500 text-white text-[11px] font-bold w-5 h-5 rounded-full flex items-center justify-center">0</span>
          </button>

          <div id="authGuest" class="flex items-center gap-2">
            <button onclick="openAuthModal('login')" class="px-3.5 py-2 rounded-xl text-sm font-medium text-slate-200 hover:bg-slate-800 transition">Giriş Yap</button>
            <button onclick="openAuthModal('register')" class="px-4 py-2 rounded-xl text-sm font-semibold bg-gradient-to-r from-violet-600 to-indigo-600 hover:from-violet-500 hover:to-indigo-500 text-white shadow-lg shadow-violet-600/25 transition">Kayıt Ol</button>
          </div>

          <div id="authUser" class="hidden items-center gap-2">
            <span id="vipBadgeNav" class="hidden px-2.5 py-1 rounded-xl bg-amber-500/20 border border-amber-500/40 text-amber-300 text-xs font-bold"></span>
            <a href="/cuzdan" class="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-sm font-semibold hover:bg-emerald-500/25 transition">
              <i data-lucide="wallet" class="w-4 h-4"></i>
              <span id="userBalance">0.00 ₺</span>
            </a>
            <a id="adminLink" href="/admin" class="hidden items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-500/20 border border-amber-500/40 text-amber-300 text-sm font-semibold hover:bg-amber-500/30 transition">
              <i data-lucide="shield" class="w-4 h-4"></i>
              <span class="hidden sm:inline">Yönetim</span>
            </a>
            <button onclick="logout()" title="Çıkış Yap" class="p-2 rounded-xl bg-slate-800/80 hover:bg-rose-500/20 hover:text-rose-400 border border-white/10 transition">
              <i data-lucide="log-out" class="w-4 h-4"></i>
            </button>
          </div>
        </div>
      </div>
      <!-- Mobile Nav -->
      <div class="lg:hidden border-t border-white/5 px-4 py-2 flex items-center gap-2 overflow-x-auto text-xs">
        <a href="/" class="px-3 py-1.5 rounded-lg bg-slate-800/70 whitespace-nowrap">Mağaza</a>
        <a href="/siparislerim" class="px-3 py-1.5 rounded-lg bg-slate-800/70 whitespace-nowrap">Siparişlerim</a>
        <a href="/cuzdan" class="px-3 py-1.5 rounded-lg bg-slate-800/70 whitespace-nowrap">Cüzdan</a>
        <a href="/blog" class="px-3 py-1.5 rounded-lg bg-slate-800/70 whitespace-nowrap">Blog</a>
        <a href="/destek" class="px-3 py-1.5 rounded-lg bg-slate-800/70 whitespace-nowrap">Destek</a>
        <a href="/sss" class="px-3 py-1.5 rounded-lg bg-slate-800/70 whitespace-nowrap">Nasıl Çalışır?</a>
      </div>
    </header>
  `;

  const modalsHtml = `
    <footer class="border-t border-white/10 py-6 text-center text-xs text-slate-500 mt-auto">
      <div class="max-w-7xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-2">
        <span>© 2026 <strong class="text-slate-300">NexaPin</strong> — Otomatik Dijital Ürün &amp; EPIN Satış Altyapısı</span>
        <div class="flex items-center gap-4">
          <a href="/blog" class="hover:text-slate-300">Blog</a>
          <a href="/sss" class="hover:text-slate-300">Nasıl Çalışır?</a>
          <a href="/destek" class="hover:text-slate-300">Destek Merkezi</a>
          <a href="/admin" class="hover:text-slate-300">Yönetim</a>
        </div>
      </div>
    </footer>

    <!-- CART DRAWER -->
    <div id="cartDrawer" class="fixed inset-0 z-50 hidden">
      <div onclick="closeCart()" class="absolute inset-0 bg-black/60 backdrop-blur-sm"></div>
      <div class="absolute right-0 top-0 bottom-0 w-full max-w-md bg-[#0d1322] border-l border-white/10 p-6 flex flex-col">
        <div class="flex items-center justify-between pb-4 border-b border-white/10">
          <h3 class="text-lg font-bold text-white flex items-center gap-2">
            <i data-lucide="shopping-cart" class="w-5 h-5 text-violet-400"></i> Sepetim
          </h3>
          <button onclick="closeCart()" class="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400">
            <i data-lucide="x" class="w-5 h-5"></i>
          </button>
        </div>
        <div id="cartItems" class="flex-1 overflow-y-auto py-4 space-y-3"></div>
        <div class="pt-4 border-t border-white/10 space-y-3">
          <div class="flex gap-2">
            <input id="couponInput" type="text" placeholder="Kupon kodu (örn: NEXA15)"
              class="flex-1 bg-slate-900 border border-white/10 rounded-xl px-3.5 py-2 text-sm text-white uppercase" />
            <button onclick="applyCoupon()" class="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold border border-white/10">Uygula</button>
          </div>
          <div id="couponStatus" class="text-xs hidden"></div>
          <div class="space-y-1 text-sm">
            <div class="flex justify-between text-slate-400"><span>Ara Toplam</span><span id="cartSubtotal">0.00 ₺</span></div>
            <div class="flex justify-between text-emerald-400 hidden" id="cartDiscountRow"><span>İndirim</span><span id="cartDiscount">-0.00 ₺</span></div>
            <div class="flex justify-between text-lg font-bold text-white pt-1"><span>Toplam</span><span id="cartTotal">0.00 ₺</span></div>
          </div>
          <button onclick="checkout()" class="w-full py-3.5 rounded-xl bg-gradient-to-r from-violet-600 to-cyan-600 hover:from-violet-500 hover:to-cyan-500 font-bold text-sm text-white shadow-lg shadow-violet-600/25 transition">
            Bakiye ile Anında Satın Al
          </button>
        </div>
      </div>
    </div>

    <!-- AUTH MODAL -->
    <div id="authModal" class="fixed inset-0 z-50 hidden items-center justify-center p-4">
      <div onclick="closeAuthModal()" class="absolute inset-0 bg-black/70 backdrop-blur-sm"></div>
      <div class="relative z-10 w-full max-w-md glass rounded-2xl p-6 border border-white/15">
        <div class="flex items-center justify-between mb-5">
          <h3 id="authTitle" class="text-xl font-bold text-white">Giriş Yap</h3>
          <button onclick="closeAuthModal()" class="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400"><i data-lucide="x" class="w-5 h-5"></i></button>
        </div>
        <form id="authForm" onsubmit="submitAuth(event)" class="space-y-4">
          <div id="regEmailWrap" class="hidden">
            <label class="block text-xs text-slate-400 mb-1">E-posta</label>
            <input id="authEmail" type="email" placeholder="ornek@mail.com" class="w-full bg-slate-900 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white" />
          </div>
          <div>
            <label class="block text-xs text-slate-400 mb-1">Kullanıcı Adı <span id="loginHint">(veya E-posta)</span></label>
            <input id="authUserInput" type="text" required class="w-full bg-slate-900 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white" />
          </div>
          <div>
            <label class="block text-xs text-slate-400 mb-1">Şifre</label>
            <input id="authPass" type="password" required class="w-full bg-slate-900 border border-white/10 rounded-xl px-4 py-2.5 text-sm text-white" />
          </div>
          <button id="authSubmitBtn" type="submit" class="w-full py-3 rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 font-semibold text-sm text-white">Giriş Yap</button>
        </form>

        <div class="my-4 flex items-center gap-3 text-[11px] text-slate-500">
          <div class="flex-1 h-px bg-white/10"></div>
          <span>veya</span>
          <div class="flex-1 h-px bg-white/10"></div>
        </div>

        <a href="/api/auth/google/login" class="w-full py-2.5 px-4 rounded-xl bg-white hover:bg-slate-100 text-slate-900 font-semibold text-sm flex items-center justify-center gap-2.5 transition">
          <svg class="w-4 h-4" viewBox="0 0 24 24"><path fill="#4285F4" d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"/><path fill="#34A853" d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"/><path fill="#FBBC05" d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"/><path fill="#EA4335" d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"/></svg>
          Google ile Devam Et
        </a>
        <div class="mt-4 text-center text-xs text-slate-400">
          <button id="authSwitchBtn" onclick="toggleAuthMode()" class="text-violet-400 hover:underline">Hesabın yok mu? Hemen kayıt ol</button>
        </div>
      </div>
    </div>

    <!-- INSTANT DELIVERY MODAL -->
    <div id="deliveryModal" class="fixed inset-0 z-50 hidden items-center justify-center p-4">
      <div class="absolute inset-0 bg-black/75 backdrop-blur-sm"></div>
      <div class="relative z-10 w-full max-w-lg glass rounded-2xl p-6 border border-emerald-500/30">
        <div class="flex items-center gap-3 mb-4">
          <div class="w-11 h-11 rounded-2xl bg-emerald-500/20 flex items-center justify-center text-emerald-400">
            <i data-lucide="check-circle-2" class="w-6 h-6"></i>
          </div>
          <div>
            <h3 class="text-xl font-bold text-white">Siparişiniz Teslim Edildi!</h3>
            <p id="delivOrderCode" class="text-xs text-emerald-400 font-mono"></p>
          </div>
        </div>
        <div id="delivItems" class="space-y-3 max-h-80 overflow-y-auto mb-5"></div>
        <a href="/siparislerim" class="block text-center w-full py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 font-semibold text-sm text-white">Siparişlerime Git</a>
      </div>
    </div>

    <div id="toast" class="fixed bottom-5 right-5 z-50 hidden px-4 py-3 rounded-xl shadow-2xl text-sm font-medium border border-white/15"></div>
  `;

  document.body.insertAdjacentHTML('afterbegin', headerHtml);
  document.body.insertAdjacentHTML('beforeend', modalsHtml);
}

function updateAuthUI() {
  const guest = document.getElementById('authGuest');
  const userBox = document.getElementById('authUser');
  const adminLink = document.getElementById('adminLink');
  if (NexaApp.user) {
    guest.classList.add('hidden');
    userBox.classList.remove('hidden');
    userBox.classList.add('flex');
    document.getElementById('userBalance').textContent = `${NexaApp.user.balance.toFixed(2)} ₺`;
    const vipEl = document.getElementById('vipBadgeNav');
    if (vipEl && NexaApp.user.vip_discount > 0) {
      vipEl.textContent = `${NexaApp.user.vip_tier} (-%${NexaApp.user.vip_discount})`;
      vipEl.classList.remove('hidden');
    }
    if (['admin', 'super_admin', 'editor', 'support'].includes(NexaApp.user.role)) {
      adminLink.classList.remove('hidden');
      adminLink.classList.add('flex');
    }
  } else {
    guest.classList.remove('hidden');
    userBox.classList.add('hidden');
    userBox.classList.remove('flex');
  }
}

function addToCart(prod, qty = 1) {
  const existing = NexaApp.cart.find(c => c.id === prod.id);
  if (existing) {
    if (existing.quantity + qty > prod.stock_count) return showToast('Maksimum stok adedine ulaştınız.', 'error');
    existing.quantity += qty;
  } else {
    NexaApp.cart.push({ id: prod.id, title: prod.title, price: prod.price, quantity: qty });
  }
  saveCart();
  showToast(`${prod.title} sepete eklendi.`, 'success');
}

function updateCartQty(pid, delta) {
  const item = NexaApp.cart.find(c => c.id === pid);
  if (!item) return;
  item.quantity += delta;
  if (item.quantity <= 0) NexaApp.cart = NexaApp.cart.filter(c => c.id !== pid);
  saveCart();
}

function saveCart() {
  localStorage.setItem('nexapin_cart', JSON.stringify(NexaApp.cart));
  renderCart();
}

function renderCart() {
  const count = NexaApp.cart.reduce((s, i) => s + i.quantity, 0);
  const countEl = document.getElementById('cartCount');
  if (countEl) countEl.textContent = count;
  const box = document.getElementById('cartItems');
  if (!box) return;
  if (!NexaApp.cart.length) {
    box.innerHTML = `<div class="text-center py-12 text-slate-500 text-sm">Sepetiniz şu an boş.</div>`;
    document.getElementById('cartSubtotal').textContent = '0.00 ₺';
    document.getElementById('cartTotal').textContent = '0.00 ₺';
    document.getElementById('cartDiscountRow').classList.add('hidden');
    return;
  }
  box.innerHTML = NexaApp.cart.map(i => `
    <div class="p-3.5 rounded-xl bg-slate-900/90 border border-white/10 flex items-center justify-between gap-3">
      <div class="min-w-0">
        <div class="text-sm font-semibold text-white truncate">${i.title}</div>
        <div class="text-xs text-slate-400">${i.price.toFixed(2)} ₺ / adet</div>
      </div>
      <div class="flex items-center gap-2">
        <button onclick="updateCartQty(${i.id}, -1)" class="w-7 h-7 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm">-</button>
        <span class="text-sm font-bold w-5 text-center">${i.quantity}</span>
        <button onclick="updateCartQty(${i.id}, 1)" class="w-7 h-7 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm">+</button>
      </div>
    </div>
  `).join('');

  const subtotal = NexaApp.cart.reduce((s, i) => s + i.price * i.quantity, 0);
  let discount = 0;
  if (NexaApp.coupon) {
    discount = subtotal * (NexaApp.coupon.discount_percent / 100);
    document.getElementById('cartDiscountRow').classList.remove('hidden');
    document.getElementById('cartDiscount').textContent = `-${discount.toFixed(2)} ₺ (%${NexaApp.coupon.discount_percent})`;
  } else {
    document.getElementById('cartDiscountRow').classList.add('hidden');
  }
  document.getElementById('cartSubtotal').textContent = `${subtotal.toFixed(2)} ₺`;
  document.getElementById('cartTotal').textContent = `${Math.max(0, subtotal - discount).toFixed(2)} ₺`;
}

async function applyCoupon() {
  const code = document.getElementById('couponInput').value.trim();
  const status = document.getElementById('couponStatus');
  if (!code) return;
  try {
    const res = await api('/api/coupons/validate', { method: 'POST', body: JSON.stringify({ code }) });
    NexaApp.coupon = res;
    status.textContent = `${res.code} kuponu uygulandı (%${res.discount_percent} indirim).`;
    status.className = 'text-xs text-emerald-400';
    status.classList.remove('hidden');
    renderCart();
  } catch (e) {
    NexaApp.coupon = null;
    status.textContent = e.message;
    status.className = 'text-xs text-rose-400';
    status.classList.remove('hidden');
    renderCart();
  }
}

async function checkout() {
  if (!NexaApp.user) {
    closeCart();
    openAuthModal('login');
    return showToast('Satın almak için lütfen giriş yapın.', 'info');
  }
  if (!NexaApp.cart.length) return showToast('Sepetiniz boş.', 'error');
  try {
    const res = await api('/api/orders/checkout', {
      method: 'POST',
      body: JSON.stringify({
        items: NexaApp.cart.map(c => ({ product_id: c.id, quantity: c.quantity })),
        coupon_code: NexaApp.coupon ? NexaApp.coupon.code : null
      })
    });
    NexaApp.user.balance = res.new_balance;
    NexaApp.cart = [];
    NexaApp.coupon = null;
    saveCart();
    updateAuthUI();
    closeCart();
    showDeliveryModal(res);
  } catch (e) {
    showToast(e.message, 'error');
  }
}

function showDeliveryModal(res) {
  document.getElementById('delivOrderCode').textContent = `Sipariş Kodu: ${res.order_code} • Ödenen: ${res.total_amount.toFixed(2)} ₺`;
  document.getElementById('delivItems').innerHTML = res.delivered_items.map(it => `
    <div class="p-4 rounded-xl bg-slate-900 border border-white/10">
      <div class="text-sm font-bold text-white mb-2">${it.product_title} (x${it.quantity})</div>
      <div class="space-y-1.5">
        ${it.keys.map(k => `
          <div class="flex items-center justify-between gap-2 bg-slate-950 px-3 py-2 rounded-lg border border-white/5">
            <code class="text-xs text-emerald-300 font-mono break-all">${k}</code>
            <button onclick="copyText('${k.replace(/'/g, "\\'")}')" class="text-xs px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 shrink-0">Kopyala</button>
          </div>
        `).join('')}
      </div>
    </div>
  `).join('');
  const modal = document.getElementById('deliveryModal');
  modal.classList.remove('hidden');
  modal.classList.add('flex');
  lucide.createIcons();
}

function openCart() { document.getElementById('cartDrawer').classList.remove('hidden'); }
function closeCart() { document.getElementById('cartDrawer').classList.add('hidden'); }

function openAuthModal(mode = 'login') {
  NexaApp.authMode = mode;
  updateAuthModalUI();
  const m = document.getElementById('authModal');
  m.classList.remove('hidden');
  m.classList.add('flex');
}
function closeAuthModal() {
  const m = document.getElementById('authModal');
  m.classList.add('hidden');
  m.classList.remove('flex');
}
function toggleAuthMode() {
  NexaApp.authMode = NexaApp.authMode === 'login' ? 'register' : 'login';
  updateAuthModalUI();
}
function updateAuthModalUI() {
  const isReg = NexaApp.authMode === 'register';
  document.getElementById('authTitle').textContent = isReg ? 'Kayıt Ol' : 'Giriş Yap';
  document.getElementById('authSubmitBtn').textContent = isReg ? 'Hesap Oluştur' : 'Giriş Yap';
  document.getElementById('regEmailWrap').classList.toggle('hidden', !isReg);
  document.getElementById('loginHint').classList.toggle('hidden', isReg);
  document.getElementById('authSwitchBtn').textContent = isReg ? 'Zaten hesabın var mı? Giriş yap' : 'Hesabın yok mu? Hemen kayıt ol';
}

async function submitAuth(e) {
  e.preventDefault();
  const ident = document.getElementById('authUserInput').value.trim();
  const pass = document.getElementById('authPass').value;
  const email = document.getElementById('authEmail').value.trim();
  try {
    const res = NexaApp.authMode === 'login'
      ? await api('/api/auth/login', { method: 'POST', body: JSON.stringify({ login: ident, password: pass }) })
      : await api('/api/auth/register', { method: 'POST', body: JSON.stringify({ username: ident, email, password: pass }) });
    NexaApp.token = res.token;
    NexaApp.user = res.user;
    localStorage.setItem('nexapin_token', res.token);
    closeAuthModal();
    updateAuthUI();
    showToast(`Hoş geldin, ${res.user.username}!`, 'success');
    window.location.reload();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function logout() {
  NexaApp.token = null;
  NexaApp.user = null;
  localStorage.removeItem('nexapin_token');
  window.location.href = '/';
}

function setFavicon(url) {
  let link = document.querySelector("link[rel~='icon']");
  if (!link) {
    link = document.createElement('link');
    link.rel = 'icon';
    document.head.appendChild(link);
  }
  link.href = url || '/favicon.ico';
}

async function bootApp(onReady) {
  setFavicon('/favicon.ico');
  injectShell();
  const gErr = new URLSearchParams(window.location.search).get('google_error');
  if (gErr) {
    const msgs = {
      not_configured: 'Google ile giriş için Admin → Entegrasyonlar kısmından Google Client ID ve Secret girilmelidir.',
      cancelled: 'Google ile giriş iptal edildi.',
      banned: 'Hesabınız askıya alınmıştır.',
      failed: 'Google ile giriş sırasında bir hata oluştu.'
    };
    setTimeout(() => showToast(msgs[gErr] || 'Google giriş hatası', 'error'), 200);
    window.history.replaceState({}, '', window.location.pathname);
  }
  try {
    const cfg = await api('/api/store/config');
    NexaApp.config = cfg;
    document.getElementById('announcementBar').textContent = cfg.settings.announcement || '';
    document.getElementById('navSiteName').textContent = cfg.settings.site_name || 'NexaPin';
    if (cfg.settings.site_favicon) setFavicon(cfg.settings.site_favicon);
  } catch (e) { console.error(e); }

  if (NexaApp.token) {
    try {
      const me = await api('/api/auth/me');
      NexaApp.user = me.user;
    } catch {
      NexaApp.token = null;
      localStorage.removeItem('nexapin_token');
    }
  }
  updateAuthUI();
  renderCart();
  if (onReady) await onReady();
  lucide.createIcons();
}
