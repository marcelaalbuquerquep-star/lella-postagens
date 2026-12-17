// Robô do Grupo VIP no WhatsApp (chip separado da Lella, conectado como "aparelho conectado").
//   node robo.mjs parear <numero>   -> pede o código de 8 letras e espera ela digitar no celular
//   node robo.mjs postar            -> posta o lote que o whatsapp_fila.py preparou (lote/lote.json)
// A sessão fica criptografada em ../wa_auth.enc (chave tirada de um segredo que já existe).
import makeWASocket, { useMultiFileAuthState, DisconnectReason, Browsers, fetchLatestBaileysVersion, prepareWAMessageMedia } from "baileys";
import pino from "pino";
import sharp from "sharp";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { execFileSync } from "node:child_process";

const AQUI = path.dirname(new URL(import.meta.url).pathname);
const RAIZ = path.resolve(AQUI, "..");
const AUTH = path.join(AQUI, "wa_auth");
const ENC = path.join(RAIZ, "wa_auth.enc");
const CONFIG = path.join(RAIZ, "whatsapp", "config.json");
const LOTE = path.join(RAIZ, "lote");
const segredo = process.env.WA_CHAVE_BASE || "";
if (!segredo) { console.log("::error::Falta o segredo para criptografar a sessão."); process.exit(1); }
const chave = crypto.createHash("sha256").update("lella-whatsapp:" + segredo).digest();
const espera = ms => new Promise(r => setTimeout(r, ms));
/* mensagens enviadas nesta rodada: se o celular de alguém do grupo não conseguir abrir ("Aguardando mensagem"),
   ele pede de novo e o robô reenvia a partir daqui */
const enviadas = new Map();
/* erro em segundo plano do WhatsApp (ex.: pedido de reenvio de outra pessoa) não pode derrubar o robô no meio da postagem */
process.on("unhandledRejection", e => console.log("  (aviso do WhatsApp ignorado: " + String(e?.message || e).slice(0, 80) + ")"));
process.on("uncaughtException", e => console.log("  (aviso do WhatsApp ignorado: " + String(e?.message || e).slice(0, 80) + ")"));

function abrirSessao() {
  fs.rmSync(AUTH, { recursive: true, force: true }); fs.mkdirSync(AUTH, { recursive: true });
  if (!fs.existsSync(ENC)) return false;
  const b = fs.readFileSync(ENC);
  const d = crypto.createDecipheriv("aes-256-gcm", chave, b.subarray(0, 12));
  d.setAuthTag(b.subarray(12, 28));
  const arquivos = JSON.parse(Buffer.concat([d.update(b.subarray(28)), d.final()]).toString());
  for (const [nome, conteudo] of Object.entries(arquivos)) fs.writeFileSync(path.join(AUTH, path.basename(nome)), conteudo);
  return true;
}
function guardarSessao() {
  const arquivos = {};
  for (const nome of fs.readdirSync(AUTH)) arquivos[nome] = fs.readFileSync(path.join(AUTH, nome), "utf8");
  const iv = crypto.randomBytes(12), c = crypto.createCipheriv("aes-256-gcm", chave, iv);
  const corpo = Buffer.concat([c.update(JSON.stringify(arquivos)), c.final()]);
  fs.writeFileSync(ENC, Buffer.concat([iv, c.getAuthTag(), corpo]));
}

/* Conecta e devolve o socket aberto. Depois do pareamento o WhatsApp pede pra reconectar (515): reconecta sozinho. */
async function conectar({ numero, limiteMs }) {
  const { state, saveCreds } = await useMultiFileAuthState(AUTH);
  const { version } = await fetchLatestBaileysVersion().catch(() => ({ version: undefined }));
  const fim = Date.now() + limiteMs;
  let pediuCodigo = false;
  for (let tentativa = 1; Date.now() < fim && tentativa <= 8; tentativa++) {
    const sock = makeWASocket({
      version, auth: state, logger: pino({ level: "silent" }), printQRInTerminal: false,
      browser: Browsers.macOS("Chrome"), markOnlineOnConnect: false, syncFullHistory: false,
      qrTimeout: numero ? 100000 : undefined,   // código de conexão vale mais tempo
      getMessage: async key => enviadas.get(key.id),
    });
    sock.ev.on("creds.update", saveCreds);
    const r = await new Promise(resolve => {
      const t = setTimeout(() => resolve({ ok: false, motivo: "tempo" }), Math.max(1000, fim - Date.now()));
      sock.ev.on("connection.update", async u => {
        if (u.qr && numero && !state.creds.registered && !pediuCodigo) {
          pediuCodigo = true;
          try {
            const codigo = await sock.requestPairingCode(numero);
            const bonito = codigo.match(/.{1,4}/g).join("-");
            console.log(`\n=========  CÓDIGO: ${bonito}  =========\n`);
            fs.writeFileSync(path.join(RAIZ, "wa_codigo.txt"), bonito + "\n");
            try { execFileSync("bash", [path.join(AQUI, "mostrar_codigo.sh")], { stdio: "inherit" }); } catch {}
          } catch (e) { console.log("Não deu pra pedir o código: " + e.message); }
        }
        if (u.connection === "open") { clearTimeout(t); resolve({ ok: true }); }
        if (u.connection === "close") {
          clearTimeout(t);
          const cod = u.lastDisconnect?.error?.output?.statusCode;
          resolve({ ok: false, motivo: cod === DisconnectReason.loggedOut ? "deslogado" : "caiu:" + cod });
        }
      });
    });
    if (r.ok) return { sock, saveCreds };
    try { sock.end(undefined); } catch {}
    if (r.motivo === "deslogado") throw new Error("DESLOGADO");
    if (r.motivo === "tempo") break;
    console.log(`  (conexão: ${r.motivo}, tentando de novo)`);
    await espera(3000);
  }
  throw new Error("não conectou");
}

async function grupos(sock) {
  const g = await sock.groupFetchAllParticipating();
  const eu = [sock.user?.id, sock.user?.lid, sock.authState?.creds?.me?.lid].filter(Boolean).map(x => String(x).split(":")[0].split("@")[0]);
  return Object.values(g).map(x => ({ id: x.id, nome: x.subject,
    admin: (x.participants || []).some(p => p.admin && [p.id, p.lid, p.jid].filter(Boolean).some(i => eu.includes(String(i).split(":")[0].split("@")[0]))) }));
}

async function parear(numero) {
  numero = String(numero || "").replace(/\D/g, "");
  if (numero.length < 12) { console.log("::error::Número inválido (use 55 + DDD + número)."); process.exit(1); }
  abrirSessao();
  console.log("Pedindo o código de conexão… (ela tem uns 10 minutos pra digitar)");
  const { sock } = await conectar({ numero, limiteMs: 11 * 60 * 1000 });
  console.log("✅ Conectado!");
  await espera(15000);   // deixa o WhatsApp terminar a primeira sincronização
  const lista = await grupos(sock).catch(() => []);
  const cfg = JSON.parse(fs.readFileSync(CONFIG, "utf8"));
  const alvo = lista.find(g => g.nome.trim().toLowerCase() === String(cfg.grupo || "").trim().toLowerCase());
  console.log(`Grupos desse número: ${lista.length} · grupo da Lella: ${alvo ? "achado" + (alvo.admin ? " (admin ✅)" : " (não é admin)") : "não achado"}`);
  fs.writeFileSync(path.join(RAIZ, "wa_grupos.txt"), lista.map(g => `${g.nome}\t${g.admin ? "admin" : "-"}`).join("\n") + "\n");
  await espera(3000); sock.end(undefined); await espera(1000);
  guardarSessao();
}

/* Todas as fotos do mesmo tamanho: quadrado 1080x1080, produto centralizado em fundo branco (senão uns posts saem maiores e outros menores) */
async function padronizar(item) {
  const arq = path.join(LOTE, item.foto);
  let img = sharp(fs.readFileSync(arq)).rotate();
  try { img = sharp(await img.flatten({ background: "#ffffff" }).trim({ threshold: 12 }).toBuffer()); } catch {}
  const quadrado = await img.resize(960, 960, { fit: "contain", background: "#ffffff" })
    .extend({ top: 60, bottom: 60, left: 60, right: 60, background: "#ffffff" })
    .flatten({ background: "#ffffff" }).jpeg({ quality: 88 }).toBuffer();
  fs.writeFileSync(arq, quadrado);
}

/* Post no formato "cartão": foto grande + nome do produto em cima, texto embaixo (a prévia do link, feita com a nossa foto) */
async function cartao(sock, item) {
  const link = (item.texto.match(/https?:\/\/\S+/) || [])[0];
  if (!link) return null;
  const linhaNome = item.texto.split("\n").find(l => l.includes("🛍")) || "";
  const titulo = linhaNome.replace(/🛍️?/g, "").replace(/[*_~]/g, "").trim() || "Oferta Lella Beauty";
  const { imageMessage } = await prepareWAMessageMedia({ image: { url: path.join(LOTE, item.foto) } },
    { upload: sock.waUploadToServer, mediaTypeOverride: "thumbnail-link" });
  if (!imageMessage || !imageMessage.jpegThumbnail) return null;
  return { text: item.texto, linkPreview: {
    "canonical-url": link, "matched-text": link, title: titulo, description: "Lella Beauty · Achadinhos de Beleza",
    jpegThumbnail: imageMessage.jpegThumbnail ? Buffer.from(imageMessage.jpegThumbnail) : undefined, highQualityThumbnail: imageMessage } };
}

async function postar() {
  if (!abrirSessao()) { console.log("Ainda não conectado (falta parear)."); return; }
  const lote = JSON.parse(fs.readFileSync(path.join(LOTE, "lote.json"), "utf8"));
  if (!lote.length) { console.log("Lote vazio."); guardarSessao(); return; }
  const cfg = JSON.parse(fs.readFileSync(CONFIG, "utf8"));
  let sock;
  try { ({ sock } = await conectar({ limiteMs: 90 * 1000 })); }
  catch (e) {
    if (e.message === "DESLOGADO") console.log("::error::O WhatsApp desconectou o robô. Precisa parear de novo.");
    throw e;
  }
  const lista = await grupos(sock);
  const alvo = lista.find(g => g.nome.trim().toLowerCase() === cfg.grupo.trim().toLowerCase())
    || lista.find(g => g.nome.toLowerCase().includes(cfg.grupo.trim().toLowerCase()));
  if (!alvo) { console.log("::error::Não achei o grupo \"" + cfg.grupo + "\" nesse número."); sock.end(undefined); guardarSessao(); process.exit(1); }
  console.log("Grupo: " + alvo.nome + (alvo.admin ? "" : "  ⚠️ o número não é admin"));
  const ok = [];
  for (const [i, item] of lote.entries()) {
    if (i > 0) await espera(20000 + Math.random() * 25000);   // espaço entre um post e outro, como uma pessoa
    try {
      await sock.sendPresenceUpdate("composing", alvo.id).catch(() => {});
      await espera(2000 + Math.random() * 2000);
      if (item.foto) await padronizar(item).catch(e => console.log("  (foto não padronizou: " + String(e?.message || e).slice(0, 60) + ")"));
      const msg = (item.foto && await cartao(sock, item).catch(e => { console.log("  (cartão não deu, vai foto+texto: " + String(e?.message || e).slice(0, 60) + ")"); return null; }))
        || (item.foto ? { image: fs.readFileSync(path.join(LOTE, item.foto)), caption: item.texto } : { text: item.texto });
      const m = await sock.sendMessage(alvo.id, msg);
      if (m?.key?.id) enviadas.set(m.key.id, m.message);
      ok.push(item.id);
      fs.writeFileSync(path.join(LOTE, "ok.json"), JSON.stringify(ok));   // já marca como postado, mesmo se cair depois
      console.log("  📲 " + item.id);
    } catch (e) {
      console.log("  ⚠️ " + item.id + ": " + String(e.message).slice(0, 100));
    }
  }
  fs.writeFileSync(path.join(LOTE, "ok.json"), JSON.stringify(ok));
  /* fica online uns minutos: quem não conseguiu abrir a mensagem pede de novo e o robô reenvia */
  console.log("Esperando os celulares do grupo receberem…");
  await espera(150000); sock.end(undefined); await espera(1000);
  guardarSessao();
}

const [modo, arg] = process.argv.slice(2);
try {
  if (modo === "parear") await parear(arg);
  else if (modo === "postar") await postar();
  else console.log("uso: node robo.mjs parear <numero> | postar");
  process.exit(0);
} catch (e) {
  console.log("::error::" + e.message);
  try { if (fs.existsSync(AUTH)) guardarSessao(); } catch {}
  process.exit(1);
}
