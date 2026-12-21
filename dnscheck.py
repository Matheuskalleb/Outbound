"""Verificador de DNS para envio de e-mail: MX, SPF, DKIM e DMARC.
Uso local:  python -m app.dnscheck seudominio.com [seletor_dkim]   (padrão do Google Workspace: google)"""
import re
import sys

import dns.exception
import dns.resolver

DOMAIN_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
SELECTOR_RE = re.compile(r"^[a-z0-9._-]{1,63}$")


class DNSLookupError(Exception):
    pass


def normalize_domain(raw: str) -> str:
    d = (raw or "").strip().lower()
    d = re.sub(r"^https?://", "", d).split("/")[0]
    if "@" in d:
        d = d.split("@")[-1]
    d = d.strip(".")
    try:
        d = d.encode("idna").decode()
    except UnicodeError:
        raise ValueError("domínio inválido")
    if not DOMAIN_RE.match(d):
        raise ValueError("domínio inválido (ex.: seudominio.com)")
    return d


def default_lookup(name: str, rtype: str) -> list[str]:
    r = dns.resolver.Resolver()
    r.timeout, r.lifetime = 4, 8
    try:
        ans = r.resolve(name, rtype)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    except (dns.exception.Timeout, dns.resolver.NoNameservers) as e:
        raise DNSLookupError(str(e) or "tempo esgotado")
    out = []
    for rd in ans:
        if rtype == "TXT":
            out.append("".join(s.decode() if isinstance(s, bytes) else s for s in rd.strings))
        elif rtype == "MX":
            out.append(f"{rd.preference} {str(rd.exchange).rstrip('.').lower()}")
    return out


def _item(status: str, message: str, found=None, fix: str | None = None) -> dict:
    return {"status": status, "message": message, "found": found or [], "fix": fix}


def _check_mx(domain, lookup):
    try:
        recs = lookup(domain, "MX")
    except DNSLookupError as e:
        return _item("unknown", f"Não foi possível consultar o MX ({e}).")
    if not recs:
        return _item("fail", "Sem registro MX: você não receberá respostas dos leads.",
                     fix="Crie os registros MX que o Google Workspace mostra na verificação do domínio.")
    hosts = [r.split()[-1] for r in recs]
    if any(h.endswith(("google.com", "googlemail.com")) for h in hosts):
        return _item("ok", "MX aponta para o Google Workspace.", recs)
    return _item("warn", "MX não aponta para o Google (ok se você usa outro provedor de e-mail).", recs)


def _check_spf(domain, lookup, google: bool):
    try:
        txts = lookup(domain, "TXT")
    except DNSLookupError as e:
        return _item("unknown", f"Não foi possível consultar o SPF ({e}).")
    spf = [t for t in txts if t.lower().startswith("v=spf1")]
    fix = "Crie um TXT em '@' com: v=spf1 include:_spf.google.com ~all"
    if not spf:
        return _item("fail", "Sem SPF: o e-mail tende a cair em spam.", fix=fix)
    if len(spf) > 1:
        return _item("fail", "Há mais de um SPF: isso invalida todos. Junte em um único registro.", spf,
                     "Deixe só um TXT que comece com v=spf1.")
    rec = spf[0]
    toks = rec.lower().split()
    if "+all" in toks:
        return _item("fail", "SPF com +all libera qualquer servidor a enviar em seu nome.", spf,
                     "Troque o final por ~all (ou -all).")
    lookups = sum(1 for t in toks[1:] if re.match(r"^[+\-~?]?(include:|a$|a:|mx$|mx:|ptr|exists:|redirect=)", t))
    msgs, status = [], "ok"
    if "~all" not in toks and "-all" not in toks:
        status = "warn"; msgs.append("termine o SPF com ~all ou -all")
    if google and "include:_spf.google.com" not in toks:
        status = "warn"; msgs.append("falta include:_spf.google.com (você usa Google)")
    if lookups > 10:
        status = "warn"; msgs.append(f"~{lookups} consultas DNS: o limite é 10 (estimativa)")
    if status == "ok":
        return _item("ok", "SPF presente e bem formado.", spf)
    return _item("warn", "SPF existe, mas: " + "; ".join(msgs) + ".", spf, fix)


def _check_dkim(domain, selector, lookup):
    name = f"{selector}._domainkey.{domain}"
    try:
        txts = lookup(name, "TXT")
    except DNSLookupError as e:
        return _item("unknown", f"Não foi possível consultar o DKIM ({e}).")
    recs = [t for t in txts if "v=dkim1" in t.lower() or "p=" in t.lower()]
    fix = ("Admin do Google → Apps → Google Workspace → Gmail → Autenticar e-mail → gerar chave de 2048 bits → "
           f"crie o TXT em '{selector}._domainkey' → clique em Iniciar autenticação.")
    if not recs:
        return _item("fail", f"Sem DKIM no seletor '{selector}' (se usa outro seletor, informe-o).", fix=fix)
    m = re.search(r"p=([A-Za-z0-9+/=\s]*)", recs[0])
    key = re.sub(r"\s", "", m.group(1)) if m else ""
    if not key:
        return _item("fail", "A chave DKIM está vazia (revogada).", [recs[0][:60] + "…"], fix)
    if len(key) < 300:
        return _item("warn", "Chave DKIM de 1024 bits: funciona, mas o recomendado é 2048.", [f"p= com {len(key)} caracteres"], fix)
    return _item("ok", "DKIM publicado (chave de 2048 bits).", [f"p= com {len(key)} caracteres"])


def _check_dmarc(domain, lookup):
    try:
        txts = lookup(f"_dmarc.{domain}", "TXT")
    except DNSLookupError as e:
        return _item("unknown", f"Não foi possível consultar o DMARC ({e}).")
    recs = [t for t in txts if t.lower().startswith("v=dmarc1")]
    fix = f"Crie um TXT em '_dmarc' com: v=DMARC1; p=none; rua=mailto:voce@{domain}"
    if not recs:
        return _item("fail", "Sem DMARC: provedores como Gmail e Yahoo exigem para envio em volume.", fix=fix)
    if len(recs) > 1:
        return _item("fail", "Há mais de um DMARC. Deixe só um.", recs)
    tags = {}
    for part in recs[0].split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            tags[k.strip().lower()] = v.strip()
    p = tags.get("p", "").lower()
    if p not in ("none", "quarantine", "reject"):
        return _item("fail", "DMARC com política (p=) inválida.", recs, fix)
    notes = []
    if p == "none":
        notes.append("p=none só monitora: ok no começo; endureça (quarantine) depois de semanas sem problemas")
    if not tags.get("rua"):
        notes.append("sem rua=: você não recebe relatórios")
    if notes:
        return _item("warn", "DMARC presente, mas: " + "; ".join(notes) + ".", recs)
    return _item("ok", "DMARC presente e com política ativa.", recs)


def check_domain(domain: str, selector: str = "google", lookup=None) -> dict:
    lookup = lookup or default_lookup
    domain = normalize_domain(domain)
    selector = (selector or "google").strip().lower()
    if not SELECTOR_RE.match(selector):
        raise ValueError("seletor DKIM inválido")
    mx = _check_mx(domain, lookup)
    google = any("google" in f for f in mx["found"])
    checks = {"mx": mx, "spf": _check_spf(domain, lookup, google),
              "dkim": _check_dkim(domain, selector, lookup), "dmarc": _check_dmarc(domain, lookup)}
    statuses = [c["status"] for c in checks.values()]
    ready = all(s in ("ok", "warn") for s in statuses)
    if "fail" in statuses:
        summary = "NÃO está pronto: corrija os itens marcados com falha antes de enviar."
    elif "unknown" in statuses:
        summary = "Não foi possível confirmar tudo (falha de consulta). Tente de novo."
    elif "warn" in statuses:
        summary = "Pronto para o teste de 5 e-mails, com avisos para melhorar."
    else:
        summary = "Tudo certo para o teste de 5 e-mails."
    steps = [c["fix"] for c in checks.values() if c["status"] in ("fail", "warn") and c["fix"]]
    return {"domain": domain, "ready": ready, "summary": summary, "checks": checks, "next_steps": steps}


def format_report(r: dict) -> str:
    icon = {"ok": "✔", "warn": "⚠", "fail": "✖", "unknown": "?"}
    lines = [f"Domínio: {r['domain']}", ""]
    for name, c in r["checks"].items():
        lines.append(f"{icon[c['status']]} {name.upper():<6} {c['message']}")
    lines += ["", r["summary"]]
    if r["next_steps"]:
        lines += ["", "O que fazer:"] + [f"  - {s}" for s in r["next_steps"]]
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python -m app.dnscheck seudominio.com [seletor_dkim]")
        sys.exit(2)
    try:
        rep = check_domain(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "google")
    except ValueError as e:
        print(f"Erro: {e}")
        sys.exit(2)
    print(format_report(rep))
    sys.exit(0 if rep["ready"] else 1)
