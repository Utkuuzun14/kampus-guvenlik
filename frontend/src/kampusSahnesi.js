// Kampüsün izometrik dijital ikizi: saf geometri (React'e bağımlı değil).
// Dünya koordinatı: x doğu, y güney, z yukarı (birim ≈ metre ölçeğinde, gerçek fotoğraflardan).
// Ana bina: ortada yuvarlak rotunda, iki yana düz geçiş, uçlarında yıldız göbekli,
// üç kollu "yonca" kanatlar (A güneyde, B kuzeyde). docs/tasarim'daki Kampus3B ile aynı.
//
// aci: "gd" güneydoğudan (hava fotoğrafı yönü), "dogu" doğu-güneydoğudan 30°, alçak kamera
// (perspektif fotoğrafı yönü). Çıktı 1000×640 viewBox'a göre.

export const GENISLIK = 1000;
export const YUKSEKLIK = 640;

const GORUNUM = {
  gd: { th: 0, S: 1.05, K: 0.5, O: { x: 395, y: 60 } },
  dogu: { th: 30, S: 1.06, K: 0.4, merkez: { x: 540, y: 335 } },
};

// Düğümlerin ikizdeki yeri. kay: etiket kartının noktaya göre kayması (açıya göre).
// Burada olmayan düğüm ikizde çizilmez (listelerde yine görünür).
export const DUGUM_IKIZ = {
  dugum1: { x: 292, y: 282, z: 74, bina: "A",
    kay: { gd: "translate(calc(-100% - 16px), -140%)", dogu: "translate(calc(-100% + 40px), calc(-100% - 30px))" } },
  dugum2: { x: 500, y: 296, z: 0, bina: null,
    kay: { gd: "translate(16px, 45%)", dogu: "translate(16px, 45%)" } },
  // Yurt kulesinin çatısı (kutu 240,-36 · 36×30 · h 78); ikiz tek harita olunca eklendi
  dugum3: { x: 258, y: -21, z: 78, bina: null,
    kay: { gd: "translate(calc(-100% - 14px), 70%)", dogu: "translate(-45%, calc(-100% - 62px))" } },
};

// Ağa katılan bilinmeyen cihazın çizildiği yer (kampüs sınırının batısı)
const YABANCI = { gd: [60, 300], dogu: [60, 470] };

const HUB = [292, 182]; // rotunda: Mosquitto + ağ nöbetçisi

const f = (n) => n.toFixed(1);

function projeksiyon(aci) {
  const G = GORUNUM[aci] ?? GORUNUM.gd;
  const TH = (G.th * Math.PI) / 180, cs = Math.cos(TH), sn = Math.sin(TH);
  const [MX, MY] = HUB;
  const C = 0.866, S = G.S, K = G.K;
  const rot = (x, y) => [MX + (x - MX) * cs - (y - MY) * sn, MY + (x - MX) * sn + (y - MY) * cs];
  const O = G.merkez
    ? { x: G.merkez.x - (MX - MY) * C * S, y: G.merkez.y - (MX + MY) * K * S }
    : G.O;
  const P = (x, y, z = 0) => {
    const [u, v] = rot(x, y);
    return [O.x + (u - v) * C * S, O.y + (u + v) * K * S - z * S];
  };
  const derin = (x, y) => { const [u, v] = rot(x, y); return u + v; };
  return { P, derin, cs, sn, S, K, C };
}

const mix = (a, b, t) => {
  const h = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  const [p, q] = [h(a), h(b)];
  return "#" + p.map((v, i) => Math.round(v + (q[i] - v) * t).toString(16).padStart(2, "0")).join("");
};

const yay = (cx, cy, r, a0, a1, n) => Array.from({ length: n + 1 }, (_, i) => {
  const t = ((a0 + ((a1 - a0) * i) / n) * Math.PI) / 180;
  return [cx + r * Math.cos(t), cy + r * Math.sin(t)];
});

const ALARM_RENK = { guney: "#3d1525", dogu: "#6b2540", ust: "#5a2236", kenar: "rgba(251,113,133,.75)", pr: "rgba(254,205,211,.45)" };
const GRI = { guney: "#1a2132", dogu: "#273045", ust: "#2a3346", kenar: "rgba(170,200,240,.12)", pr: "transparent" };
const YOL = { guney: "#232a3a", dogu: "#2c3446", ust: "#3a4255", pr: "transparent" };

// alarmliBinalar: Set("A" | "B") — alarmdaki düğümün binası kırmızı çizilir
export function sahneKur(aci = "gd", alarmliBinalar = new Set()) {
  const { P, derin, cs, sn, S, K, C } = projeksiyon(aci);
  const pts = (a) => a.map(([x, y, z]) => P(x, y, z).map(f).join(",")).join(" ");
  const dikdortgen = (x, y, w, d) => pts([[x, y, 0], [x + w, y, 0], [x + w, y + d, 0], [x, y + d, 0]]);
  const cizgi = (a, b) => {
    const [p, q] = [P(...a), P(...b)];
    return `M${f(p[0])} ${f(p[1])}L${f(q[0])} ${f(q[1])}`;
  };
  const daire = (cx, cy, r) => Array.from({ length: 21 }, (_, i) => {
    const t = (i / 20) * Math.PI * 2;
    const [X, Y] = P(cx + r * Math.cos(t), cy + r * Math.sin(t));
    return (i ? "L" : "M") + f(X) + " " + f(Y);
  }).join("");

  // ---- Zemin ----
  const zemin = [], cz = [];
  const yer = (x, y, w, d, dolgu, kenar = "transparent") => zemin.push({ p: dikdortgen(x, y, w, d), dolgu, kenar });
  yer(0, -40, 650, 630, "#070c16", "rgba(120,150,200,.10)");
  yer(150, 22, 500, 568, "#0a111e");
  yer(0, 4, 650, 14, "#141d2e"); yer(132, 18, 12, 572, "#141d2e"); yer(400, 230, 12, 360, "#121a2a");
  yer(0, 55, 110, 230, "#0b1220");
  yer(585, 60, 60, 270, "#0b1d16");
  yer(420, 60, 150, 110, "#111a2a", "rgba(120,150,200,.16)");
  for (let i = 0; i < 9; i++) {
    cz.push(cizgi([432 + i * 15, 68, 0], [432 + i * 15, 92, 0]), cizgi([432 + i * 15, 136, 0], [432 + i * 15, 160, 0]));
  }
  yer(330, 210, 46, 34, "rgba(160,60,72,.55)"); // kırmızı tuğla meydan
  yer(344, 150, 56, 64, "#0e1626");
  const saha = (x, y, w, d) => {
    yer(x - 6, y - 6, w + 12, d + 12, "#0c1a14", "rgba(52,211,153,.25)");
    yer(x, y, w, d, "#0f3a2a");
    cz.push(
      cizgi([x + 3, y + 3, 0], [x + w - 3, y + 3, 0]), cizgi([x + w - 3, y + 3, 0], [x + w - 3, y + d - 3, 0]),
      cizgi([x + w - 3, y + d - 3, 0], [x + 3, y + d - 3, 0]), cizgi([x + 3, y + d - 3, 0], [x + 3, y + 3, 0]),
      cizgi([x + 3, y + d / 2, 0], [x + w - 3, y + d / 2, 0]), daire(x + w / 2, y + d / 2, Math.min(w, d) * 0.12));
  };
  saha(165, 385, 108, 150); saha(310, 385, 85, 78); saha(310, 475, 85, 110);
  yer(412, 240, 168, 125, "#0d2a1f", "rgba(52,211,153,.25)");
  for (const [x, y, w] of [[420, 250, 46], [474, 250, 46], [528, 250, 46]]) {
    yer(x, y, w, 40, "#5a2230", "rgba(232,238,248,.3)");
    cz.push(cizgi([x + w / 2, y, 0], [x + w / 2, y + 40, 0]));
  }
  for (const [x, y, w] of [[424, 306, 66], [500, 306, 66]]) {
    yer(x, y, w, 46, "#0f4466", "rgba(232,238,248,.35)");
    cz.push(cizgi([x, y + 23, 0], [x + w, y + 23, 0]));
  }

  // ---- Hacimler: tabanı verilen prizma; yalnızca bakana dönük yüzler çizilir ----
  const nesneler = [];
  const prizma = (taban, h, o = {}) => {
    const n = taban.length;
    const cx = o.cx ?? taban.reduce((s, p) => s + p[0], 0) / n;
    const cy = o.cy ?? taban.reduce((s, p) => s + p[1], 0) / n;
    const z0 = o.z0 ?? 0;
    const alan = taban.reduce((s, a, i) => { const b = taban[(i + 1) % n]; return s + a[0] * b[1] - b[0] * a[1]; }, 0);
    const guney = o.guney ?? "#26344f", dogu = o.dogu ?? "#3d5175", kat = o.kat ?? 0;
    const yuzler = [], pc = [];
    for (let i = 0; i < n; i++) {
      const a = taban[i], b = taban[(i + 1) % n];
      let nx = b[1] - a[1], ny = -(b[0] - a[0]);
      if (alan < 0) { nx = -nx; ny = -ny; }
      [nx, ny] = [nx * cs - ny * sn, nx * sn + ny * cs];
      if (nx + ny <= 0) continue;
      const t = nx / (Math.abs(nx) + Math.abs(ny));
      yuzler.push({
        d: derin(a[0], a[1]) + derin(b[0], b[1]),
        p: pts([[a[0], a[1], z0], [b[0], b[1], z0], [b[0], b[1], h], [a[0], a[1], h]]),
        renk: mix(guney, dogu, (t + 1) / 2),
      });
      for (let k = 1; k <= kat; k++) {
        const z = z0 + ((h - z0) / (kat + 1)) * k + (o.bant ? 0 : -2);
        pc.push(cizgi([a[0], a[1], z], [b[0], b[1], z]));
      }
    }
    yuzler.sort((u, v) => u.d - v.d);
    const tepe = P(cx, cy, h + (o.tepe ?? 0));
    const ucl = [...(o.mahya ?? []).map((i) => taban[i]), ...(o.kirisler ?? [])];
    const cati = ucl.map(([x, y]) => {
      const [X, Y] = P(x, y, h);
      return `M${f(tepe[0])} ${f(tepe[1])}L${f(X)} ${f(Y)}`;
    }).join("");
    nesneler.push({
      derinlik: o.derinlik ?? derin(cx, cy), agac: false, yuzler, pencere: pc.join(""),
      pencereRenk: o.pr ?? "rgba(103,232,249,.35)", pencereKalin: o.bant ? 3 : 3.2,
      pencereDash: o.bant ? undefined : "4 5",
      ust: pts(taban.map(([x, y]) => [x, y, h])), ustRenk: o.ust ?? "#4f6386",
      kenar: o.kenar ?? "rgba(170,200,240,.28)", cati,
    });
  };
  const kutu = (x, y, w, d, h, o) => prizma([[x, y], [x + w, y], [x + w, y + d], [x, y + d]], h, o);

  const rad = (d) => (d * Math.PI) / 180;
  const kes = (p, d, q, e) => {
    const c = d[0] * e[1] - d[1] * e[0];
    const s2 = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / c;
    return [p[0] + s2 * d[0], p[1] + s2 * d[1]];
  };
  // Yonca kanat: kolların kenar çizgileri iç köşelerde kesişir; uçlar düz
  const yonca = (cx, cy, kollar, h, o = {}) => {
    const k = [...kollar].sort((u, v) => u.a - v.a), taban = [];
    const yon = (q) => [Math.cos(rad(q.a)), Math.sin(rad(q.a))];
    const kenar = (q, isaret) => {
      const [dx, dy] = yon(q);
      return [[cx - isaret * q.w * dy, cy + isaret * q.w * dx], [dx, dy]];
    };
    k.forEach((q, i) => {
      const on = k[(i + k.length - 1) % k.length];
      const [p1, d1] = kenar(on, 1), [p2, d2] = kenar(q, -1);
      taban.push(kes(p1, d1, p2, d2));
      const [dx, dy] = yon(q), ux = cx + q.L * dx, uy = cy + q.L * dy;
      taban.push([ux + q.w * dy, uy - q.w * dx], [ux - q.w * dy, uy + q.w * dx]);
    });
    const uclar = k.filter((q) => q.uc).map((q) => { const [dx, dy] = yon(q); return [cx + q.L * dx, cy + q.L * dy]; });
    prizma(taban, h, { kat: 4, cx, cy, kirisler: uclar, tepe: 6, ...o });
    prizma(yay(cx, cy, 13, 22.5, 382.5, 8).slice(0, 8), h + 5, {
      z0: h, cx, cy, mahya: [0, 1, 2, 3, 4, 5, 6, 7], tepe: 5, derinlik: derin(cx, cy) + 0.5,
      pr: "transparent", ust: o.ust ?? "#5b6f92", guney: o.guney, dogu: o.dogu, kenar: o.kenar,
    });
  };
  const kollarB = [{ a: 90, w: 16, L: 62 }, { a: 30, w: 18, L: 52, uc: true }, { a: 150, w: 18, L: 52, uc: true }, { a: 270, w: 18, L: 52, uc: true }];
  const kollarA = [{ a: 270, w: 16, L: 62 }, { a: 90, w: 18, L: 52, uc: true }, { a: 210, w: 18, L: 52, uc: true }, { a: 330, w: 18, L: 52, uc: true }];

  const agac = (x, y, r = 9) => {
    const [X, Y] = P(x, y, 0);
    nesneler.push({ derinlik: derin(x, y), agac: true, x: f(X), y: f(Y), ty: f(Y - r * 1.4 * S),
      r: f(r * S), gr: f(r * 1.1 * S), gry: f(r * 0.5 * S) });
  };

  // Sanayi (kampüs dışı) ve kırmızı konteynerler
  kutu(10, 70, 95, 70, 22, GRI); kutu(15, 165, 85, 55, 18, GRI);
  for (const [x, y] of [[88, 240], [88, 252], [88, 264]]) {
    kutu(x, y, 26, 8, 7, { guney: "#431b1b", dogu: "#5e2525", ust: "#6b2b2b", kenar: "transparent", pr: "transparent" });
  }
  // Yurt (kampüs dışı, yolun kuzeyi)
  kutu(240, -36, 36, 30, 78, { kat: 6 }); kutu(320, -30, 130, 24, 50, { kat: 4 });

  yonca(292, 82, kollarB, 66, alarmliBinalar.has("B") ? ALARM_RENK : {});
  prizma(yay(292, 182, 52, 0, 360, 36).slice(0, 36), 60, {
    kat: 4, bant: true, mahya: [0, 4, 9, 13, 18, 22, 27, 31], tepe: 7, pr: "rgba(103,232,249,.55)" });
  prizma(yay(292, 182, 12, 22.5, 382.5, 8).slice(0, 8), 71, {
    z0: 60, cx: 292, cy: 182, mahya: [0, 1, 2, 3, 4, 5, 6, 7], tepe: 4, derinlik: derin(292, 182) + 0.5,
    pr: "transparent", ust: "#5b6f92" });
  prizma([[338, 160], [356, 160], [356, 204], [338, 204]], 12, { ...GRI, ust: "#33405a", derinlik: derin(347, 182) });
  yonca(292, 282, kollarA, 66, alarmliBinalar.has("A") ? ALARM_RENK : {});
  kutu(170, 360, 232, 16, 9, YOL); kutu(284, 376, 16, 214, 9, YOL); // kapalı yol

  for (let x = 160; x < 640; x += 26) agac(x, 28, 7);
  for (let y = 75; y < 325; y += 22) { agac(600, y, 9); agac(625, y + 11, 8); }
  let t = 7;
  const rnd = () => { t = (t * 9301 + 49297) % 233280; return t / 233280; };
  for (let i = 0; i < 46; i++) agac(425 + rnd() * 215, 385 + rnd() * 200, 8 + rnd() * 6);
  for (let i = 0; i < 6; i++) agac(150 + rnd() * 10, 395 + i * 32, 7);
  nesneler.sort((a, b) => a.derinlik - b.derinlik);

  // ---- Canlı katmanın yerleri ----
  const yuzde = (X, Y) => ({ sol: `${f((X / GENISLIK) * 100)}%`, ust: `${f((Y / YUKSEKLIK) * 100)}%` });
  const [hx, hy] = P(HUB[0], HUB[1], 76), [, hyz] = P(HUB[0], HUB[1], 0);
  const hub = { x: hx, y: hy, yz: hyz, bas: K / C };
  const dugumYeri = (id) => {
    const d = DUGUM_IKIZ[id];
    if (!d) return null;
    const [X, Y] = P(d.x, d.y, d.z + 30), [, Ya] = P(d.x, d.y, d.z);
    return { x: X, y: Y, yAlt: Ya, bina: d.bina, kay: d.kay[aci] ?? d.kay.gd, ...yuzde(X, Y) };
  };
  const [yx, yy] = P(...(YABANCI[aci] ?? YABANCI.gd), 0);
  const yabanci = { x: yx, y: yy, ...yuzde(yx, yy), kay: aci === "dogu" ? "translate(-20%, 18px)" : "translate(-50%, 18px)" };
  const sinir = cizgi([150, 22, 0], [150, 590, 0]) + cizgi([150, 22, 0], [650, 22, 0]);

  const et = (ad, x, y, z, ton = "ikincil", kay = "translate(-50%, -50%)") => {
    const [X, Y] = P(x, y, z);
    return { ad, ton, kay, ...yuzde(X, Y) };
  };
  const etiketler = [
    et("Rotunda · Mosquitto + nöbetçi", 292, 182, 76, "vurgu", "translate(-50%, calc(-100% - 22px))"),
    et("B Kanadı", 292, 82, 66, "ikincil", "translate(24px, -120%)"),
    et("Ana giriş", 372, 182, 0),
    et("Halı sahalar", 219, 460, 0),
    et("Kapalı yol", 292, 560, 25),
    et("Otopark", 470, 62, 0),
    et("Yurt · kampüs dışı", 258, -21, 78, "sessiz", "translate(-50%, calc(-100% - 6px))"),
    et("Park", 615, 320, 30),
    et("Sanayi bölgesi · kampüs dışı", 55, 100, 50, "sessiz"),
  ];

  return { zemin, cizgiler: cz.join(""), nesneler, hub, dugumYeri, yabanci, sinir, etiketler };
}
