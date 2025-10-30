import streamlit as st
import pandas as pd
import mysql.connector
import hashlib
import secrets
from datetime import datetime
import os

# Configuração da página
st.set_page_config(
    page_title="Sistema de Gerenciamento de POPs e Rotas",
    page_icon="📊",
    layout="wide"
)

# Configuração do banco MySQL
def get_db_connection():
    """Estabelece conexão com o MySQL"""
    return mysql.connector.connect(
        host=os.getenv('DB_HOST', 'localhost'),
        user=os.getenv('DB_USER', 'root'),
        password=os.getenv('DB_PASSWORD', ''),
        database=os.getenv('DB_NAME', 'pops_rotas'),
        charset='utf8mb4',
        collation='utf8mb4_unicode_ci'
    )

# Funções de segurança
def hash_password(password):
    """Gera hash da senha"""
    return hashlib.sha256(password.encode()).hexdigest()

def generate_session_token():
    """Gera token de sessão seguro"""
    return secrets.token_hex(32)

# Inicialização do banco de dados
def init_db():
    """Verifica se as tabelas existem, cria se necessário"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Verificar se as tabelas existem (apenas verificação)
        cursor.execute("SHOW TABLES LIKE 'usuarios'")
        if not cursor.fetchone():
            st.warning("Tabelas não encontradas. Execute o script SQL fornecido para criar a estrutura do banco.")
    
    except Exception as e:
        st.error(f"Erro ao verificar banco de dados: {e}")
    finally:
        cursor.close()
        conn.close()

# Funções para gerenciamento de usuários
def criar_usuario(username, password, nome_completo, matricula, permissao='USER'):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT INTO usuarios (username, password_hash, nome_completo, matricula, permissao)
            VALUES (%s, %s, %s, %s, %s)
        ''', (username, hash_password(password), nome_completo, matricula, permissao))
        conn.commit()
        return True
    except mysql.connector.IntegrityError:
        return False
    finally:
        cursor.close()
        conn.close()

def verificar_login(username, password):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, username, nome_completo, permissao, matricula 
        FROM usuarios 
        WHERE username = %s AND password_hash = %s AND ativo = 1
    ''', (username, hash_password(password)))
    usuario = cursor.fetchone()
    cursor.close()
    conn.close()
    
    if usuario:
        return {
            'id': usuario[0],
            'username': usuario[1],
            'nome_completo': usuario[2],
            'permissao': usuario[3],
            'matricula': usuario[4]
        }
    return None

def get_all_usuarios():
    conn = get_db_connection()
    df = pd.read_sql('''
        SELECT id, username, nome_completo, matricula, permissao, data_criacao 
        FROM usuarios 
        WHERE ativo = 1
    ''', conn)
    conn.close()
    return df

def excluir_usuario(usuario_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('UPDATE usuarios SET ativo = 0 WHERE id = %s', (usuario_id,))
    conn.commit()
    cursor.close()
    conn.close()

# Funções para operações no banco de dados - POPs
def add_pop(nome_pop, localizacao, capacidade):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('INSERT INTO pops (nome_pop, localizacao, capacidade) VALUES (%s, %s, %s)',
                  (nome_pop, localizacao, capacidade))
    conn.commit()
    cursor.close()
    conn.close()

def get_all_pops():
    conn = get_db_connection()
    df = pd.read_sql('''
        SELECT p.*, COUNT(r.id) as quantidade_rotas 
        FROM pops p 
        LEFT JOIN rotas r ON p.id = r.pop_id 
        GROUP BY p.id
    ''', conn)
    conn.close()
    return df

def delete_pop(pop_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # MySQL com ON DELETE CASCADE vai automaticamente deletar as rotas e cidades relacionadas
        cursor.execute('DELETE FROM pops WHERE id = %s', (pop_id,))
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        cursor.close()
        conn.close()

# Funções para operações no banco de dados - Cidades
def add_cidade(nome_cidade, pop_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('INSERT INTO cidades (nome_cidade, pop_id) VALUES (%s, %s)',
                  (nome_cidade, pop_id))
    conn.commit()
    cursor.close()
    conn.close()

def get_cidades_by_pop(pop_id):
    conn = get_db_connection()
    df = pd.read_sql('SELECT * FROM cidades WHERE pop_id = %s ORDER BY nome_cidade', conn, params=(pop_id,))
    conn.close()
    return df

def get_all_cidades():
    conn = get_db_connection()
    df = pd.read_sql('''
        SELECT c.*, p.nome_pop 
        FROM cidades c 
        LEFT JOIN pops p ON c.pop_id = p.id 
        ORDER BY p.nome_pop, c.nome_cidade
    ''', conn)
    conn.close()
    return df

def delete_cidade(cidade_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Primeiro verifica se existem rotas vinculadas a esta cidade
        cursor.execute('SELECT COUNT(*) FROM rotas WHERE cidade_id = %s', (cidade_id,))
        count_rotas = cursor.fetchone()[0]
        
        if count_rotas > 0:
            return False, f"Não é possível excluir a cidade pois existem {count_rotas} rota(s) vinculada(s) a ela."
        
        # Se não houver rotas vinculadas, exclui a cidade
        cursor.execute('DELETE FROM cidades WHERE id = %s', (cidade_id,))
        conn.commit()
        return True, "Cidade excluída com sucesso!"
    except Exception as e:
        conn.rollback()
        return False, f"Erro ao excluir cidade: {e}"
    finally:
        cursor.close()
        conn.close()

# Funções para operações no banco de dados - Rotas
def add_rota(pop_id, cidade_id, nome_rota):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('INSERT INTO rotas (pop_id, cidade_id, nome_rota) VALUES (%s, %s, %s)',
                  (pop_id, cidade_id, nome_rota))
    conn.commit()
    cursor.close()
    conn.close()

def get_rotas_by_pop(pop_id):
    conn = get_db_connection()
    df = pd.read_sql('''
        SELECT r.*, c.nome_cidade, p.nome_pop 
        FROM rotas r 
        LEFT JOIN cidades c ON r.cidade_id = c.id 
        LEFT JOIN pops p ON r.pop_id = p.id 
        WHERE r.pop_id = %s 
        ORDER BY r.data_criacao ASC, r.id ASC
    ''', conn, params=(pop_id,))
    conn.close()
    return df

def get_rotas_by_cidade(cidade_id):
    conn = get_db_connection()
    df = pd.read_sql('''
        SELECT r.*, c.nome_cidade, p.nome_pop 
        FROM rotas r 
        LEFT JOIN cidades c ON r.cidade_id = c.id 
        LEFT JOIN pops p ON r.pop_id = p.id 
        WHERE r.cidade_id = %s 
        ORDER BY r.data_criacao ASC, r.id ASC
    ''', conn, params=(cidade_id,))
    conn.close()
    return df

def update_status_rota(rota_id, status_lancamento, status_fusao, observacoes_lancamento=None, observacoes_fusao=None, status_alimentacao=None, usuario=None):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE rotas 
        SET status_lancamento = %s, status_fusao = %s, observacoes_lancamento = %s, 
            observacoes_fusao = %s, status_alimentacao = %s, 
            data_atualizacao = CURRENT_TIMESTAMP, usuario_atualizacao = %s
        WHERE id = %s
    ''', (status_lancamento, status_fusao, observacoes_lancamento, observacoes_fusao, status_alimentacao, usuario, rota_id))
    conn.commit()
    cursor.close()
    conn.close()

def delete_rota(rota_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM rotas WHERE id = %s', (rota_id,))
    conn.commit()
    cursor.close()
    conn.close()

def get_estatisticas_status():
    conn = get_db_connection()
    df_lancamento = pd.read_sql('SELECT status_lancamento as status, COUNT(*) as count FROM rotas GROUP BY status_lancamento', conn)
    df_fusao = pd.read_sql('SELECT status_fusao as status, COUNT(*) as count FROM rotas GROUP BY status_fusao', conn)
    conn.close()
    return df_lancamento, df_fusao

# Função para gerar relatório copiável (mantida igual)
def gerar_relatorio_copiavel(pop_nome, rotas_df):
    """Gera um relatório formatado para cópia"""
    
    # Mapeamento de emojis para status
    emojis_lancamento = {
        "PENDENTE": "☑️",
        "EM ANDAMENTO": "⚙️",
        "FINALIZADA": "✅"
    }
    
    emojis_fusao = {
        "PENDENTE": "☑️",
        "EM ANDAMENTO": "⚙️",
        "FINALIZADA": "✳️"
    }
    
    emojis_alimentacao = {
        "ALIMENTADA": "✴️",
        "EM PRODUÇÃO": "⚙️",
        "SEM SINAL PARCIAL": "⚠️",
        "SEM SINAL TOTAL": "🚫"
    }
    
    relatorio = f"POP {pop_nome}\n"
    relatorio += "LEGENDA: (LANÇAMENTO: PENDENTE ☑️ / EM ANDAMENTO ⚙️ / FINALIZADA ✅)\n"
    relatorio += "(FUSÃO: PENDENTE ☑️ / EM ANDAMENTO: ALIMENTADA ✴️, SEM SINAL PARCIAL ⚠️ / SEM SINAL TOTAL 🚫/ FINALIZADA ✳️)\n\n"
    
    for _, rota in rotas_df.iterrows():
        # Emoji do lançamento
        emoji_lancamento = emojis_lancamento.get(rota['status_lancamento'], "☑️")
        
        # Emoji da fusão
        if rota['status_fusao'] == "EM ANDAMENTO" and rota['status_alimentacao']:
            emoji_fusao = emojis_alimentacao.get(rota['status_alimentacao'], "⚙️")
        else:
            emoji_fusao = emojis_fusao.get(rota['status_fusao'], "☑️")
        
        # Usuário da última atualização
        usuario = rota['usuario_atualizacao'] or 'N/A'
        
        relatorio += f"{rota['nome_rota']} - {emoji_lancamento}{emoji_fusao} {rota['nome_cidade']} ({usuario})\n"
    
    return relatorio

# Sistema de autenticação (mantido igual)
def login():
    st.sidebar.title("🔐 Login")
    
    with st.sidebar.form("login_form"):
        username = st.text_input("Usuário")
        password = st.text_input("Senha", type="password")
        submitted = st.form_submit_button("Entrar")
        
        if submitted:
            usuario = verificar_login(username, password)
            if usuario:
                st.session_state['usuario'] = usuario
                st.session_state['logado'] = True
                st.session_state['token'] = generate_session_token()
                st.sidebar.success(f"Bem-vindo, {usuario['nome_completo']}!")
                st.rerun()
            else:
                st.sidebar.error("Usuário ou senha inválidos!")

def logout():
    st.session_state.clear()
    st.rerun()

def usuario_eh_admin():
    return st.session_state.get('usuario', {}).get('permissao') == 'ADMIN'

# Inicializar banco de dados
init_db()

# O resto do código (interface principal) permanece EXATAMENTE IGUAL
# Apenas substitua a parte acima no seu código original

# ... (o resto do código da interface permanece igual)
