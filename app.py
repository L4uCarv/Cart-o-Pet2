from datetime import date
from pathlib import Path

import streamlit as st

from services.supabase_client import cliente, erro

st.set_page_config(page_title="CartãoPet", page_icon="🐾", layout="wide")

css = Path(__file__).parent / "assets" / "style.css"
if css.exists():
  st.markdown(f"<style>{css.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

sb = cliente()  # um cliente por sessão (ver services/supabase_client.py)
if "user_id" not in st.session_state:
  st.session_state["user_id"] = None

if "flash" in st.session_state:
  st.success(st.session_state.pop("flash"))


def carregar_perfil(user):
  dados = sb.table("perfis").select("nome, papel, subscricao_valida_ate, avisos_email").eq("id", user.id).execute().data
  if not dados:
    raise RuntimeError("Perfil não encontrado. Contacta a administração.")
  st.session_state.update(
      user_id=user.id, user_email=user.email,
      user_nome=dados[0]["nome"], papel=dados[0]["papel"],
      subscricao_ate=dados[0].get("subscricao_valida_ate"),
      avisos_email=bool(dados[0].get("avisos_email", True)),
  )


st.sidebar.title("🐾 CartãoPet")

def recuperar_palavra_passe():
  """Recuperação por código: 1) pede o código por e-mail; 2) código + nova palavra-passe."""
  etapa = st.session_state.get("rec_etapa", 1)
  if etapa == 1:
    st.sidebar.caption("Indica o e-mail da conta. Enviamos um código de 6 dígitos.")
    with st.sidebar.form("form_rec1"):
      email = st.text_input("E-mail")
      pedir = st.form_submit_button("Enviar código")
    if pedir:
      if "@" not in email:
        st.sidebar.warning("Indica um e-mail válido.")
        return
      try:
        sb.auth.reset_password_for_email(email.strip())
        st.session_state.update(rec_etapa=2, rec_email=email.strip())
        st.rerun()
      except Exception as e:
        txt = erro(e).lower()
        st.sidebar.error("Aguarda um minuto antes de pedir outro código." if "rate" in txt or "seconds" in txt else erro(e))
    return

  st.sidebar.success(f"Se existir uma conta com {st.session_state['rec_email']}, enviámos um código. Verifica também o spam.")
  with st.sidebar.form("form_rec2"):
    codigo = st.text_input("Código recebido por e-mail")
    nova = st.text_input("Nova palavra-passe (mín. 8 caracteres)", type="password")
    conf = st.text_input("Repete a nova palavra-passe", type="password")
    alterar = st.form_submit_button("Alterar palavra-passe")
  if alterar:
    if len(nova) < 8:
      st.sidebar.warning("A palavra-passe deve ter 8 ou mais caracteres.")
    elif nova != conf:
      st.sidebar.warning("As palavras-passe não coincidem.")
    elif not codigo.strip():
      st.sidebar.warning("Indica o código recebido por e-mail.")
    else:
      try:
        sb.auth.verify_otp({"email": st.session_state["rec_email"], "token": codigo.strip(), "type": "recovery"})
        sb.auth.update_user({"password": nova})
        sb.auth.sign_out()
        for k in ("rec_etapa", "rec_email", "sb"):
          st.session_state.pop(k, None)
        st.session_state["flash"] = "Palavra-passe alterada. Entra com a nova palavra-passe."
        st.rerun()
      except Exception as e:
        st.sidebar.error("Código inválido ou expirado. Pede um novo código." if "token" in erro(e).lower() or "expired" in erro(e).lower() else erro(e))
  if st.sidebar.button("Pedir novo código / mudar de e-mail"):
    for k in ("rec_etapa", "rec_email"):
      st.session_state.pop(k, None)
    st.rerun()


if not st.session_state["user_id"]:
  modo = st.sidebar.radio("Modo", ["Entrar", "Criar conta", "Recuperar palavra-passe"])
  if modo == "Recuperar palavra-passe":
    recuperar_palavra_passe()
  else:
    with st.sidebar.form("form_auth"):
      nome = st.text_input("Nome completo") if modo == "Criar conta" else ""
      email = st.text_input("E-mail")
      senha = st.text_input("Palavra-passe (mín. 8 caracteres)", type="password")
      ok = st.form_submit_button("Entrar" if modo == "Entrar" else "Criar conta")
    if ok:
      try:
        if modo == "Entrar":
          carregar_perfil(sb.auth.sign_in_with_password({"email": email.strip(), "password": senha}).user)
          st.rerun()
        else:
          if not nome.strip() or len(senha) < 8:
            st.sidebar.warning("Indica o nome e uma palavra-passe com 8 ou mais caracteres.")
          else:
            res = sb.auth.sign_up({
                "email": email.strip(), "password": senha,
                "options": {"data": {"nome": nome.strip()}},  # o servidor cria o perfil
            })
            if res.session:
              carregar_perfil(res.user)
              st.rerun()
            else:
              st.sidebar.success("Conta criada. Confirma o e-mail e depois entra.")
      except Exception as e:
        st.sidebar.error(erro(e))
  st.title("🐾 CartãoPet")
  st.info("Entra ou cria uma conta na barra lateral. Todas as contas começam como **Tutor**; "
          "as contas Canil e Veterinário pedem-se depois, dentro da app, e são aprovadas pela administração. "
          "Esqueceste a palavra-passe? Escolhe **Recuperar palavra-passe**.")
  st.stop()

st.sidebar.info(f"**{st.session_state['user_nome']}**\n\n{st.session_state['user_email']}\n\nPerfil: **{st.session_state['papel'].upper()}**")
if st.session_state["papel"] in ("tutor", "criador", "clinica"):
  ate = st.session_state.get("subscricao_ate")
  if ate and date.fromisoformat(ate) >= date.today():
    st.sidebar.success(f"Subscrição ativa até {date.fromisoformat(ate).strftime('%d/%m/%Y')}")
  else:
    st.sidebar.warning("Sem subscrição ativa")
avisos = st.sidebar.toggle("📧 Receber lembretes por e-mail", value=st.session_state.get("avisos_email", True), key="tg_avisos",
                           help="Avisos de vacinas e desparasitações, 7 dias antes e no dia.")
if avisos != st.session_state.get("avisos_email", True):
  try:
    sb.table("perfis").update({"avisos_email": avisos}).eq("id", st.session_state["user_id"]).execute()
    st.session_state["avisos_email"] = avisos
    st.sidebar.success("Preferência guardada.")
  except Exception as e:
    st.sidebar.error(erro(e))
if st.sidebar.button("🔄 Atualizar perfil"):
  carregar_perfil(sb.auth.get_user().user)
  st.rerun()
if st.sidebar.button("Terminar sessão", type="primary"):
  try:
    sb.auth.sign_out()
  finally:
    st.session_state.clear()
    st.rerun()

papel = st.session_state["papel"]
if papel == "tutor":
  from views.tutor_view import render_tutor_dashboard
  render_tutor_dashboard(sb)
elif papel == "criador":
  from views.criador_view import render_criador_dashboard
  render_criador_dashboard(sb)
elif papel == "clinica":
  from views.clinica_view import render_clinica_dashboard
  render_clinica_dashboard(sb)
elif papel in ("super_admin", "financeiro"):
  from views.admin_view import render_admin_dashboard
  render_admin_dashboard(sb, papel)
else:
  st.warning(f"Perfil sem painel disponível: {papel}")
