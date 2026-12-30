"""Envio diário dos lembretes de vacinas e desparasitações (corre no GitHub Actions).

Variáveis de ambiente: SUPABASE_URL, SUPABASE_SERVICE_KEY, SMTP_HOST, SMTP_PORT, SMTP_USER,
SMTP_PASSWORD, SMTP_FROM, EMPRESA_NOME, APP_URL e (opcional) DRY_RUN=1 para só mostrar o que seria enviado.
A chave service_role NUNCA deve estar no código nem na app: só nos Secrets do GitHub.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services import email_service, lembretes  # noqa: E402


def main() -> int:
  from supabase import create_client

  dry = os.getenv("DRY_RUN", "").strip().lower() in ("1", "true", "sim", "yes")
  cfg = {k: os.getenv(k) for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM")}
  if not dry and not email_service.configurado(cfg):
    print("ERRO: SMTP não configurado (SMTP_HOST, SMTP_USER, SMTP_PASSWORD).")
    return 2
  sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
  linhas = sb.rpc("lembretes_a_enviar").execute().data or []
  print(f"{len(linhas)} aviso(s) por enviar{' (modo de teste: nada será enviado)' if dry else ''}.")

  def enviar(para, assunto, texto, html):
    return email_service.enviar_html(cfg, para, assunto, texto, html)

  def marcar(rows):
    sb.table("lembretes_enviados").upsert(rows, on_conflict="registo_id,aviso", ignore_duplicates=True).execute()

  r = lembretes.processar(linhas, enviar, marcar, empresa=os.getenv("EMPRESA_NOME") or "CartãoPet",
                          app_url=os.getenv("APP_URL") or "", dry_run=dry)
  print(f"{r['avisos']} aviso(s) em {r['destinatarios']} e-mail(s).")
  for email, msg in r["falhas"]:
    print(f"FALHA para {email}: {msg}")
  return 1 if r["falhas"] else 0


if __name__ == "__main__":
  sys.exit(main())
