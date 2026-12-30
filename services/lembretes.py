"""Lembretes por e-mail das próximas doses de vacinas e desparasitações.

Sem dependências do Streamlit: é usado pela app (botão do administrador) e pelo
script diário (scripts/enviar_lembretes.py, GitHub Actions).
"""
from collections import OrderedDict
from datetime import date
from html import escape

TIPOS = {"vacina": "Vacina", "desparasitacao": "Desparasitação"}


def quando(dias: int) -> str:
  if dias > 1:
    return f"em {dias} dias"
  if dias == 1:
    return "amanhã"
  if dias == 0:
    return "hoje"
  return f"em atraso há {-dias} dia{'s' if dias < -1 else ''}"


def agrupar(linhas: list) -> list:
  """Um grupo por destinatário: [{email, nome, itens: [linha, ...]}]."""
  grupos = OrderedDict()
  for l in linhas:
    g = grupos.setdefault(l["tutor_email"], {"email": l["tutor_email"], "nome": l.get("tutor_nome") or "", "itens": []})
    g["itens"].append(l)
  return list(grupos.values())


def _data(d) -> str:
  return date.fromisoformat(str(d)[:10]).strftime("%d/%m/%Y")


def montar(grupo: dict, empresa: str = "CartãoPet", app_url: str = ""):
  """Devolve (assunto, texto, html) do e-mail de um destinatário."""
  itens = grupo["itens"]
  n = len(itens)
  urgente = any(i["dias"] <= 0 for i in itens)
  assunto = f"{empresa}: {'vacinas e desparasitações a tratar' if urgente else 'próximas vacinas e desparasitações'} ({n})"
  nome = grupo["nome"].split(" ")[0] if grupo["nome"] else ""
  saudacao = f"Olá {nome}," if nome else "Olá,"

  linhas_txt = [f"- {i['animal_nome']}: {TIPOS.get(i['tipo'], i['tipo'])} {i['produto']} - {_data(i['proxima_dose'])} ({quando(i['dias'])})"
                for i in itens]
  rodape_txt = "Para deixar de receber estes lembretes, desativa «Receber lembretes por e-mail» na barra lateral da app."
  texto = "\n".join([saudacao, "", "Estas são as próximas doses de vacinas e desparasitações dos teus animais:", "", *linhas_txt, "",
                     "Confirma sempre a data e o produto com o teu veterinário.",
                     *([f"Abrir a app: {app_url}"] if app_url else []), "", rodape_txt, f"- {empresa}"])

  def cor(dias):
    return "#B42318" if dias < 0 else ("#B45309" if dias <= 1 else "#1F7A4D")
  linhas_html = "".join(
      f"<tr><td style='padding:6px 10px;border-bottom:1px solid #eee'>{escape(i['animal_nome'])}</td>"
      f"<td style='padding:6px 10px;border-bottom:1px solid #eee'>{escape(TIPOS.get(i['tipo'], i['tipo']))}: {escape(i['produto'])}</td>"
      f"<td style='padding:6px 10px;border-bottom:1px solid #eee'>{_data(i['proxima_dose'])}</td>"
      f"<td style='padding:6px 10px;border-bottom:1px solid #eee;color:{cor(i['dias'])};font-weight:bold'>{escape(quando(i['dias']))}</td></tr>"
      for i in itens)
  botao = (f"<p><a href='{escape(app_url, quote=True)}' style='background:#4F46E5;color:#fff;padding:10px 16px;border-radius:8px;"
           f"text-decoration:none'>Abrir o CartãoPet</a></p>") if app_url else ""
  html = (f"<div style='font-family:Arial,sans-serif;color:#222;max-width:620px'>"
          f"<h2 style='color:#4F46E5'>🐾 {escape(empresa)}</h2><p>{escape(saudacao)}</p>"
          f"<p>Estas são as próximas doses de vacinas e desparasitações dos teus animais:</p>"
          f"<table style='border-collapse:collapse;width:100%;font-size:14px'>"
          f"<tr style='background:#f3f4f6;text-align:left'><th style='padding:6px 10px'>Animal</th><th style='padding:6px 10px'>O quê</th>"
          f"<th style='padding:6px 10px'>Data</th><th style='padding:6px 10px'>Quando</th></tr>{linhas_html}</table>"
          f"<p style='font-size:13px;color:#555'>Confirma sempre a data e o produto com o teu veterinário.</p>{botao}"
          f"<p style='font-size:12px;color:#888'>{escape(rodape_txt)}</p></div>")
  return assunto, texto, html


def processar(linhas: list, enviar_fn, marcar_fn, empresa: str = "CartãoPet", app_url: str = "", dry_run: bool = False) -> dict:
  """Envia um e-mail por destinatário e regista os avisos enviados.

  enviar_fn(para, assunto, texto, html) -> (ok, mensagem)
  marcar_fn([{registo_id, aviso, destinatario}, ...]) -> None
  """
  res = {"destinatarios": 0, "avisos": 0, "falhas": []}
  for g in agrupar(linhas):
    assunto, texto, html = montar(g, empresa, app_url)
    if dry_run:
      res["destinatarios"] += 1
      res["avisos"] += len(g["itens"])
      continue
    ok, msg = enviar_fn(g["email"], assunto, texto, html)
    if not ok:
      res["falhas"].append((g["email"], msg))
      continue
    marcar_fn([{"registo_id": i["registo_id"], "aviso": i["aviso"], "destinatario": g["email"]} for i in g["itens"]])
    res["destinatarios"] += 1
    res["avisos"] += len(g["itens"])
  return res
