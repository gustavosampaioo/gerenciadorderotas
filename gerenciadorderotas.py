import streamlit as st
import pandas as pd
import mysql.connector
import hashlib
import secrets
from datetime import datetime

# Configuração da página
st.set_page_config(
    page_title="Sistema de Gerenciamento de POPs e Rotas",
    page_icon="📊",
    layout="wide"
)

# Configuração do banco MySQL usando secrets.toml
def get_db_connection():
    """Estabelece conexão com o MySQL usando secrets"""
    try:
        conn = mysql.connector.connect(
            host=st.secrets["db"]["host"],
            user=st.secrets["db"]["user"],
            password=st.secrets["db"]["password"],
            database=st.secrets["db"]["database"],
            charset='utf8mb4',
            collation='utf8mb4_unicode_ci'
        )
        return conn
    except mysql.connector.Error as e:
        st.error(f"Erro de conexão com o banco de dados: {e}")
        return None
    except KeyError as e:
        st.error(f"Configuração do banco de dados não encontrada nos secrets: {e}")
        st.info("""
        **Configure o arquivo secrets.toml:**
        
        Crie um arquivo `.streamlit/secrets.toml` com:
        ```toml
        [db]
        host = "localhost"
        user = "seu_usuario"
        password = "sua_senha"
        database = "pops_rotas"
        ```
        """)
        return None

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
    if conn is None:
        return
    
    cursor = conn.cursor()
    
    try:
        # Verificar se as tabelas existem
        cursor.execute("SHOW TABLES LIKE 'usuarios'")
        if not cursor.fetchone():
            st.warning("""
            **Banco de dados não inicializado!**
            
            Execute o script SQL no seu MySQL para criar as tabelas.
            """)
    
    except Exception as e:
        st.error(f"Erro ao verificar banco de dados: {e}")
    finally:
        cursor.close()
        conn.close()

# Funções para gerenciamento de usuários
def criar_usuario(username, password, nome_completo, matricula, permissao='USER'):
    conn = get_db_connection()
    if conn is None:
        return False
        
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
    if conn is None:
        return None
        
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
    if conn is None:
        return pd.DataFrame()
        
    df = pd.read_sql('''
        SELECT id, username, nome_completo, matricula, permissao, data_criacao 
        FROM usuarios 
        WHERE ativo = 1
    ''', conn)
    conn.close()
    return df

def excluir_usuario(usuario_id):
    conn = get_db_connection()
    if conn is None:
        return
        
    cursor = conn.cursor()
    cursor.execute('UPDATE usuarios SET ativo = 0 WHERE id = %s', (usuario_id,))
    conn.commit()
    cursor.close()
    conn.close()

# Funções para operações no banco de dados - POPs
def add_pop(nome_pop, localizacao, capacidade):
    conn = get_db_connection()
    if conn is None:
        return
        
    cursor = conn.cursor()
    cursor.execute('INSERT INTO pops (nome_pop, localizacao, capacidade) VALUES (%s, %s, %s)',
                  (nome_pop, localizacao, capacidade))
    conn.commit()
    cursor.close()
    conn.close()

def get_all_pops():
    conn = get_db_connection()
    if conn is None:
        return pd.DataFrame()
        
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
    if conn is None:
        return
        
    cursor = conn.cursor()
    try:
        cursor.execute('DELETE FROM pops WHERE id = %s', (pop_id,))
        conn.commit()
    except Exception as e:
        conn.rollback()
        st.error(f"Erro ao excluir POP: {e}")
    finally:
        cursor.close()
        conn.close()

# Funções para operações no banco de dados - Cidades
def add_cidade(nome_cidade, pop_id):
    conn = get_db_connection()
    if conn is None:
        return
        
    cursor = conn.cursor()
    cursor.execute('INSERT INTO cidades (nome_cidade, pop_id) VALUES (%s, %s)',
                  (nome_cidade, pop_id))
    conn.commit()
    cursor.close()
    conn.close()

def get_cidades_by_pop(pop_id):
    conn = get_db_connection()
    if conn is None:
        return pd.DataFrame()
        
    df = pd.read_sql('SELECT * FROM cidades WHERE pop_id = %s ORDER BY nome_cidade', conn, params=(pop_id,))
    conn.close()
    return df

def get_all_cidades():
    conn = get_db_connection()
    if conn is None:
        return pd.DataFrame()
        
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
    if conn is None:
        return False, "Erro de conexão com o banco"
        
    cursor = conn.cursor()
    try:
        cursor.execute('SELECT COUNT(*) FROM rotas WHERE cidade_id = %s', (cidade_id,))
        count_rotas = cursor.fetchone()[0]
        
        if count_rotas > 0:
            return False, f"Não é possível excluir a cidade pois existem {count_rotas} rota(s) vinculada(s) a ela."
        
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
    if conn is None:
        return
        
    cursor = conn.cursor()
    cursor.execute('INSERT INTO rotas (pop_id, cidade_id, nome_rota) VALUES (%s, %s, %s)',
                  (pop_id, cidade_id, nome_rota))
    conn.commit()
    cursor.close()
    conn.close()

def get_rotas_by_pop(pop_id):
    conn = get_db_connection()
    if conn is None:
        return pd.DataFrame()
        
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
    if conn is None:
        return pd.DataFrame()
        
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
    if conn is None:
        return
        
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
    if conn is None:
        return
        
    cursor = conn.cursor()
    cursor.execute('DELETE FROM rotas WHERE id = %s', (rota_id,))
    conn.commit()
    cursor.close()
    conn.close()

def get_estatisticas_status():
    conn = get_db_connection()
    if conn is None:
        return pd.DataFrame(), pd.DataFrame()
        
    df_lancamento = pd.read_sql('SELECT status_lancamento as status, COUNT(*) as count FROM rotas GROUP BY status_lancamento', conn)
    df_fusao = pd.read_sql('SELECT status_fusao as status, COUNT(*) as count FROM rotas GROUP BY status_fusao', conn)
    conn.close()
    return df_lancamento, df_fusao

# Função para gerar relatório copiável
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

# Sistema de autenticação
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

# Interface principal
def main():
    # Verificar se usuário está logado
    if 'logado' not in st.session_state or not st.session_state['logado']:
        login()
        return
    
    # Header com informações do usuário
    col1, col2, col3 = st.columns([3, 1, 1])
    with col1:
        st.title("📊 Sistema de Gerenciamento de POPs e Rotas")
    with col2:
        usuario = st.session_state['usuario']
        st.write(f"**Usuário:** {usuario['nome_completo']}")
    with col3:
        if st.button("🚪 Sair"):
            logout()
    
    st.write(f"**Permissão:** {'Administrador' if usuario_eh_admin() else 'Usuário'} | **Matrícula:** {usuario['matricula']}")
    st.markdown("---")
    
    # Menu baseado na permissão
    if usuario_eh_admin():
        menu_options = ["Cadastrar POP", "Cadastrar Cidade", "Listar POPs", "Listar Cidades", "Gerenciar Rotas", "Visualizar Rotas", "Estatísticas", "Gerenciar Usuários"]
    else:
        menu_options = ["Visualizar Rotas", "Estatísticas"]
    
    menu = st.sidebar.selectbox("Menu", menu_options)
    
    if menu == "Cadastrar POP" and usuario_eh_admin():
        st.header("📝 Cadastrar Novo POP")
        
        with st.form("cadastro_pop"):
            col1, col2 = st.columns(2)
            
            with col1:
                nome_pop = st.text_input("Nome do POP*")
                localizacao = st.text_input("Localização")
            
            with col2:
                capacidade = st.number_input("Capacidade", min_value=1, value=100)
            
            submitted = st.form_submit_button("Cadastrar POP")
            
            if submitted:
                if nome_pop:
                    add_pop(nome_pop, localizacao, capacidade)
                    st.success(f"POP '{nome_pop}' cadastrado com sucesso!")
                    st.rerun()
                else:
                    st.error("Nome do POP é obrigatório!")
    
    elif menu == "Cadastrar Cidade" and usuario_eh_admin():
        st.header("🏙️ Cadastrar Nova Cidade")
        
        pops_df = get_all_pops()
        
        if not pops_df.empty:
            with st.form("cadastro_cidade"):
                col1, col2 = st.columns(2)
                
                with col1:
                    nome_cidade = st.text_input("Nome da Cidade*")
                
                with col2:
                    pop_options = {f"{row['nome_pop']} (ID: {row['id']})": row['id'] for _, row in pops_df.iterrows()}
                    selected_pop = st.selectbox("Selecione o POP*:", list(pop_options.keys()))
                    pop_id = pop_options[selected_pop]
                
                submitted = st.form_submit_button("Cadastrar Cidade")
                
                if submitted:
                    if nome_cidade:
                        add_cidade(nome_cidade, pop_id)
                        st.success(f"Cidade '{nome_cidade}' cadastrada com sucesso no POP '{selected_pop}'!")
                        st.rerun()
                    else:
                        st.error("Nome da cidade é obrigatório!")
        else:
            st.info("Cadastre um POP primeiro para vincular cidades.")
    
    elif menu == "Listar POPs" and usuario_eh_admin():
        st.header("📋 Lista de POPs")
        
        pops_df = get_all_pops()
        
        if not pops_df.empty:
            pops_df_display = pops_df.copy()
            pops_df_display['data_criacao'] = pd.to_datetime(pops_df_display['data_criacao']).dt.strftime('%d/%m/%Y %H:%M')
            
            st.dataframe(pops_df_display, use_container_width=True)
            
            st.subheader("Ações")
            pop_options = {f"{row['nome_pop']} (ID: {row['id']})": row['id'] for _, row in pops_df.iterrows()}
            selected_pop = st.selectbox("Selecione um POP para ações:", list(pop_options.keys()))
            
            col1, col2 = st.columns(2)
            
            with col1:
                if st.button("🗑️ Excluir POP Selecionado"):
                    pop_id = pop_options[selected_pop]
                    delete_pop(pop_id)
                    st.success("POP excluído com sucesso!")
                    st.rerun()
            
            with col2:
                if st.button("🔄 Atualizar Lista"):
                    st.rerun()
                    
        else:
            st.info("Nenhum POP cadastrado ainda.")
    
    elif menu == "Listar Cidades" and usuario_eh_admin():
        st.header("🏙️ Lista de Cidades")
        
        cidades_df = get_all_cidades()
        
        if not cidades_df.empty:
            cidades_df_display = cidades_df.copy()
            cidades_df_display['data_criacao'] = pd.to_datetime(cidades_df_display['data_criacao']).dt.strftime('%d/%m/%Y %H:%M')
            
            st.dataframe(cidades_df_display, use_container_width=True)
            
            st.subheader("Ações")
            cidade_options = {f"{row['nome_cidade']} (POP: {row['nome_pop']})": row['id'] for _, row in cidades_df.iterrows()}
            selected_cidade = st.selectbox("Selecione uma cidade para excluir:", list(cidade_options.keys()))
            
            if st.button("🗑️ Excluir Cidade Selecionada"):
                cidade_id = cidade_options[selected_cidade]
                sucesso, mensagem = delete_cidade(cidade_id)
                if sucesso:
                    st.success(mensagem)
                else:
                    st.error(mensagem)
                st.rerun()
                    
        else:
            st.info("Nenhuma cidade cadastrada ainda.")
    
    elif menu == "Gerenciar Rotas" and usuario_eh_admin():
        st.header("🛣️ Gerenciar Rotas")
        
        pops_df = get_all_pops()
        
        if not pops_df.empty:
            # Selecionar POP
            pop_options = {f"{row['nome_pop']} (ID: {row['id']})": row['id'] for _, row in pops_df.iterrows()}
            selected_pop = st.selectbox("Selecione um POP:", list(pop_options.keys()))
            pop_id = pop_options[selected_pop]
            
            # Buscar cidades do POP selecionado
            cidades_df = get_cidades_by_pop(pop_id)
            
            if not cidades_df.empty:
                # Adicionar nova rota
                st.subheader("Adicionar Nova Rota")
                col1, col2, col3 = st.columns([2, 2, 1])
                
                with col1:
                    nome_rota = st.text_input("Nome da Rota*")
                
                with col2:
                    cidade_options = {row['nome_cidade']: row['id'] for _, row in cidades_df.iterrows()}
                    selected_cidade = st.selectbox("Selecione a Cidade*:", list(cidade_options.keys()))
                    cidade_id = cidade_options[selected_cidade]
                
                with col3:
                    if st.button("➕ Adicionar Rota"):
                        if nome_rota:
                            add_rota(pop_id, cidade_id, nome_rota)
                            st.success(f"Rota '{nome_rota}' adicionada para a cidade '{selected_cidade}'!")
                            st.rerun()
                        else:
                            st.error("Digite um nome para a rota!")
                
                # Listar e gerenciar rotas do POP selecionado
                st.subheader(f"Rotas do POP: {selected_pop}")
                rotas_df = get_rotas_by_pop(pop_id)
                
                if not rotas_df.empty:
                    for _, rota in rotas_df.iterrows():
                        with st.expander(f"🛣️ {rota['nome_rota']} - Cidade: {rota['nome_cidade']}"):
                            col1, col2 = st.columns(2)
                            
                            with col1:
                                st.subheader("📡 Status Lançamento")
                                status_lancamento = st.selectbox(
                                    "Status Lançamento:",
                                    ["PENDENTE", "EM ANDAMENTO", "FINALIZADA"],
                                    key=f"lanc_{rota['id']}",
                                    index=["PENDENTE", "EM ANDAMENTO", "FINALIZADA"].index(rota['status_lancamento'])
                                )
                                
                                if status_lancamento == "EM ANDAMENTO":
                                    observacoes_lancamento = st.text_area(
                                        "Observações Lançamento:",
                                        value=rota['observacoes_lancamento'] if rota['observacoes_lancamento'] else "",
                                        key=f"obs_lanc_{rota['id']}",
                                        height=100,
                                        placeholder="Digite observações sobre o andamento do lançamento..."
                                    )
                                else:
                                    observacoes_lancamento = rota['observacoes_lancamento']
                            
                            with col2:
                                st.subheader("🔗 Status Fusão")
                                status_fusao = st.selectbox(
                                    "Status Fusão:",
                                    ["PENDENTE", "EM ANDAMENTO", "FINALIZADA"],
                                    key=f"fusao_{rota['id']}",
                                    index=["PENDENTE", "EM ANDAMENTO", "FINALIZADA"].index(rota['status_fusao'])
                                )
                                
                                # Inicializar status_alimentacao com o valor atual
                                status_alimentacao = rota['status_alimentacao']
                                
                                if status_fusao == "EM ANDAMENTO":
                                    st.write("**Status Alimentação:**")
                                    
                                    # Seleção do status de alimentação
                                    status_alimentacao = st.selectbox(
                                        "Selecione o Status de Alimentação:",
                                        ["ALIMENTADA", "EM PRODUÇÃO", "SEM SINAL PARCIAL", "SEM SINAL TOTAL"],
                                        key=f"alim_select_{rota['id']}",
                                        index=0 if not rota['status_alimentacao'] else ["ALIMENTADA", "EM PRODUÇÃO", "SEM SINAL PARCIAL", "SEM SINAL TOTAL"].index(rota['status_alimentacao'])
                                    )
                                    
                                    # Mostrar status atual da alimentação
                                    if rota['status_alimentacao']:
                                        st.info(f"Status atual: {rota['status_alimentacao']}")
                                    
                                    observacoes_fusao = st.text_area(
                                        "Observações Fusão:",
                                        value=rota['observacoes_fusao'] if rota['observacoes_fusao'] else "",
                                        key=f"obs_fusao_{rota['id']}",
                                        height=100,
                                        placeholder="Digite observações sobre o andamento da fusão..."
                                    )
                                else:
                                    observacoes_fusao = rota['observacoes_fusao']
                            
                            # Botões de ação
                            col_btn1, col_btn2, col_btn3 = st.columns([1, 1, 2])
                            with col_btn1:
                                if st.button("💾 Salvar Alterações", key=f"save_{rota['id']}"):
                                    update_status_rota(rota['id'], status_lancamento, status_fusao, 
                                                      observacoes_lancamento, observacoes_fusao, 
                                                      status_alimentacao, usuario['username'])
                                    st.success("Status atualizado!")
                                    st.rerun()
                            
                            with col_btn2:
                                if st.button("🗑️ Excluir Rota", key=f"del_{rota['id']}"):
                                    delete_rota(rota['id'])
                                    st.success("Rota excluída!")
                                    st.rerun()
                            
                            # Informações da rota
                            if rota['data_criacao']:
                                data_criacao_formatada = pd.to_datetime(rota['data_criacao']).strftime('%d/%m/%Y %H:%M')
                                st.caption(f"Data de criação: {data_criacao_formatada}")
                            
                            if rota['data_atualizacao']:
                                data_atualizacao_formatada = pd.to_datetime(rota['data_atualizacao']).strftime('%d/%m/%Y %H:%M')
                                usuario_atualizacao = rota['usuario_atualizacao'] or 'N/A'
                                st.caption(f"Última atualização: {data_atualizacao_formatada} por {usuario_atualizacao}")
                else:
                    st.info("Este POP não possui rotas cadastradas.")
            else:
                st.info("Este POP não possui cidades cadastradas. Cadastre cidades primeiro.")
                
        else:
            st.info("Cadastre um POP primeiro para gerenciar rotas.")
    
    elif menu == "Visualizar Rotas":
        st.header("👀 Visualizar e Atualizar Rotas")
        
        pops_df = get_all_pops()
        
        if not pops_df.empty:
            pop_options = {f"{row['nome_pop']} (ID: {row['id']})": row['id'] for _, row in pops_df.iterrows()}
            selected_pop = st.selectbox("Selecione um POP para visualizar rotas:", list(pop_options.keys()))
            pop_id = pop_options[selected_pop]
            
            # Extrair apenas o nome do POP (remover o ID)
            pop_nome = selected_pop.split(' (ID:')[0]
            
            st.subheader(f"Rotas do POP: {pop_nome}")
            rotas_df = get_rotas_by_pop(pop_id)
            
            # Botão para copiar relatório
            if not rotas_df.empty:
                col1, col2 = st.columns([3, 1])
                with col2:
                    if st.button("📋 Copiar Relatório", use_container_width=True):
                        relatorio = gerar_relatorio_copiavel(pop_nome, rotas_df)
                        st.code(relatorio, language='text')
                        st.success("Relatório gerado! Copie o texto acima.")
            
            if not rotas_df.empty:
                st.info(f"Total de rotas encontradas: {len(rotas_df)}")
                
                # Exibir as rotas em expanders
                for _, rota in rotas_df.iterrows():
                    # Criar um badge de status resumido
                    status_lancamento = rota['status_lancamento']
                    status_fusao = rota['status_fusao']
                    
                    # Definir cores para os status
                    cores_lancamento = {
                        "PENDENTE": "🔴",
                        "EM ANDAMENTO": "🟡", 
                        "FINALIZADA": "🟢"
                    }
                    
                    cores_fusao = {
                        "PENDENTE": "🔴",
                        "EM ANDAMENTO": "🟡",
                        "FINALIZADA": "🟢"
                    }
                    
                    # Definir cores para status de alimentação
                    cores_alimentacao = {
                        "ALIMENTADA": "🟢",
                        "EM PRODUÇÃO": "🟡",
                        "SEM SINAL PARCIAL": "🟠",
                        "SEM SINAL TOTAL": "🔴"
                    }
                    
                    # Texto do expander
                    expander_text = f"🛣️ {rota['nome_rota']} - Cidade: {rota['nome_cidade']} - Lançamento: {cores_lancamento[status_lancamento]} {status_lancamento} - Fusão: {cores_fusao[status_fusao]} {status_fusao}"
                    
                    # Adicionar status de alimentação se existir
                    if rota['status_alimentacao']:
                        expander_text += f" - Alimentação: {cores_alimentacao.get(rota['status_alimentacao'], '⚪')} {rota['status_alimentacao']}"
                    
                    with st.expander(expander_text, expanded=False):
                        col1, col2 = st.columns(2)
                        
                        with col1:
                            st.subheader("📡 Status Lançamento")
                            status_lancamento = st.selectbox(
                                "Status Lançamento:",
                                ["PENDENTE", "EM ANDAMENTO", "FINALIZADA"],
                                key=f"lanc_view_{rota['id']}",
                                index=["PENDENTE", "EM ANDAMENTO", "FINALIZADA"].index(rota['status_lancamento'])
                            )
                            
                            if status_lancamento == "EM ANDAMENTO":
                                observacoes_lancamento = st.text_area(
                                    "Observações Lançamento:",
                                    value=rota['observacoes_lancamento'] if rota['observacoes_lancamento'] else "",
                                    key=f"obs_lanc_view_{rota['id']}",
                                    height=100,
                                    placeholder="Digite observações sobre o andamento do lançamento..."
                                )
                            else:
                                observacoes_lancamento = rota['observacoes_lancamento']
                        
                        with col2:
                            st.subheader("🔗 Status Fusão")
                            status_fusao = st.selectbox(
                                "Status Fusão:",
                                ["PENDENTE", "EM ANDAMENTO", "FINALIZADA"],
                                key=f"fusao_view_{rota['id']}",
                                index=["PENDENTE", "EM ANDAMENTO", "FINALIZADA"].index(rota['status_fusao'])
                            )
                            
                            # Inicializar status_alimentacao com o valor atual
                            status_alimentacao = rota['status_alimentacao']
                            
                            if status_fusao == "EM ANDAMENTO":
                                st.write("**Status Alimentação:**")
                                
                                # Seleção do status de alimentação
                                status_alimentacao = st.selectbox(
                                    "Selecione o Status de Alimentação:",
                                    ["ALIMENTADA", "EM PRODUÇÃO", "SEM SINAL PARCIAL", "SEM SINAL TOTAL"],
                                    key=f"alim_select_view_{rota['id']}",
                                    index=0 if not rota['status_alimentacao'] else ["ALIMENTADA", "EM PRODUÇÃO", "SEM SINAL PARCIAL", "SEM SINAL TOTAL"].index(rota['status_alimentacao'])
                                )
                                
                                # Mostrar status atual da alimentação
                                if rota['status_alimentacao']:
                                    st.info(f"Status atual: {rota['status_alimentacao']}")
                                
                                observacoes_fusao = st.text_area(
                                    "Observações Fusão:",
                                    value=rota['observacoes_fusao'] if rota['observacoes_fusao'] else "",
                                    key=f"obs_fusao_view_{rota['id']}",
                                    height=100,
                                    placeholder="Digite observações sobre o andamento da fusão..."
                                )
                            else:
                                observacoes_fusao = rota['observacoes_fusao']
                        
                        # Botões de ação
                        col_btn1, col_btn2, col_btn3 = st.columns([1, 1, 2])
                        with col_btn1:
                            if st.button("💾 Salvar Alterações", key=f"save_view_{rota['id']}"):
                                update_status_rota(rota['id'], status_lancamento, status_fusao, 
                                                  observacoes_lancamento, observacoes_fusao, 
                                                  status_alimentacao, usuario['username'])
                                st.success("Status atualizado!")
                                st.rerun()
                        
                        with col_btn2:
                            if usuario_eh_admin():
                                if st.button("🗑️ Excluir Rota", key=f"del_view_{rota['id']}"):
                                    delete_rota(rota['id'])
                                    st.success("Rota excluída!")
                                    st.rerun()
                        
                        # Informações da rota
                        if rota['data_criacao']:
                            data_criacao_formatada = pd.to_datetime(rota['data_criacao']).strftime('%d/%m/%Y %H:%M')
                            st.caption(f"Data de criação: {data_criacao_formatada}")
                        
                        if rota['data_atualizacao']:
                            data_atualizacao_formatada = pd.to_datetime(rota['data_atualizacao']).strftime('%d/%m/%Y %H:%M')
                            usuario_atualizacao = rota['usuario_atualizacao'] or 'N/A'
                            st.caption(f"Última atualização: {data_atualizacao_formatada} por {usuario_atualizacao}")
                
                # Botão para atualizar a lista
                if st.button("🔄 Atualizar Lista de Rotas"):
                    st.rerun()
                    
            else:
                st.info("Este POP não possui rotas cadastradas.")
        else:
            st.info("Nenhum POP cadastrado no sistema.")
    
    elif menu == "Estatísticas":
        st.header("📈 Estatísticas do Sistema")
        
        pops_df = get_all_pops()
        cidades_df = get_all_cidades()
        df_lancamento, df_fusao = get_estatisticas_status()
        
        if not pops_df.empty:
            col1, col2, col3, col4 = st.columns(4)
            
            total_pops = len(pops_df)
            total_cidades = len(cidades_df) if not cidades_df.empty else 0
            total_rotas = pops_df['quantidade_rotas'].sum()
            
            with col1:
                st.metric("Total de POPs", total_pops)
            
            with col2:
                st.metric("Total de Cidades", total_cidades)
            
            with col3:
                st.metric("Total de Rotas", total_rotas)
            
            with col4:
                if total_pops > 0:
                    media_rotas = total_rotas / total_pops
                    st.metric("Média de rotas por POP", f"{media_rotas:.1f}")
                else:
                    st.metric("Média de rotas por POP", "0")
            
            # Gráfico de rotas por POP
            st.subheader("Rotas por POP")
            if total_rotas > 0:
                chart_data = pops_df[['nome_pop', 'quantidade_rotas']].set_index('nome_pop')
                st.bar_chart(chart_data)
            else:
                st.info("Nenhuma rota cadastrada para exibir gráfico.")
            
            # Status das rotas - Lançamento
            st.subheader("Status de Lançamento das Rotas")
            if not df_lancamento.empty:
                col1, col2 = st.columns([1, 2])
                
                with col1:
                    st.dataframe(df_lancamento, use_container_width=True)
                
                with col2:
                    st.bar_chart(df_lancamento.set_index('status'))
            else:
                st.info("Nenhuma rota cadastrada para análise de status de lançamento.")
            
            # Status das rotas - Fusão
            st.subheader("Status de Fusão das Rotas")
            if not df_fusao.empty:
                col1, col2 = st.columns([1, 2])
                
                with col1:
                    st.dataframe(df_fusao, use_container_width=True)
                
                with col2:
                    st.bar_chart(df_fusao.set_index('status'))
            else:
                st.info("Nenhuma rota cadastrada para análise de status de fusão.")
            
        else:
            st.info("Nenhum dado disponível para estatísticas.")
    
    elif menu == "Gerenciar Usuários" and usuario_eh_admin():
        st.header("👥 Gerenciar Usuários")
        
        tab1, tab2 = st.tabs(["Cadastrar Novo Usuário", "Lista de Usuários"])
        
        with tab1:
            st.subheader("Cadastrar Novo Usuário")
            
            with st.form("cadastro_usuario"):
                col1, col2 = st.columns(2)
                
                with col1:
                    username = st.text_input("Nome de usuário*")
                    nome_completo = st.text_input("Nome completo*")
                    matricula = st.text_input("Matrícula*")
                
                with col2:
                    password = st.text_input("Senha*", type="password")
                    confirm_password = st.text_input("Confirmar senha*", type="password")
                    permissao = st.selectbox("Permissão", ["USER", "ADMIN"])
                
                submitted = st.form_submit_button("Cadastrar Usuário")
                
                if submitted:
                    if not all([username, nome_completo, matricula, password, confirm_password]):
                        st.error("Todos os campos são obrigatórios!")
                    elif password != confirm_password:
                        st.error("As senhas não coincidem!")
                    elif len(password) < 4:
                        st.error("A senha deve ter pelo menos 4 caracteres!")
                    else:
                        if criar_usuario(username, password, nome_completo, matricula, permissao):
                            st.success(f"Usuário '{username}' cadastrado com sucesso!")
                            st.rerun()
                        else:
                            st.error("Erro ao cadastrar usuário. Nome de usuário ou matrícula já existem.")
        
        with tab2:
            st.subheader("Usuários Cadastrados")
            
            usuarios_df = get_all_usuarios()
            
            if not usuarios_df.empty:
                usuarios_df_display = usuarios_df.copy()
                usuarios_df_display['data_criacao'] = pd.to_datetime(usuarios_df_display['data_criacao']).dt.strftime('%d/%m/%Y %H:%M')
                
                st.dataframe(usuarios_df_display, use_container_width=True)
                
                st.subheader("Ações")
                usuario_options = {f"{row['nome_completo']} ({row['username']})": row['id'] for _, row in usuarios_df.iterrows() if row['username'] != 'admin'}
                
                if usuario_options:
                    selected_usuario = st.selectbox("Selecione um usuário para excluir:", list(usuario_options.keys()))
                    
                    if st.button("🗑️ Excluir Usuário Selecionado"):
                        usuario_id = usuario_options[selected_usuario]
                        excluir_usuario(usuario_id)
                        st.success("Usuário excluído com sucesso!")
                        st.rerun()
                else:
                    st.info("Nenhum usuário disponível para exclusão (exceto admin).")
            else:
                st.info("Nenhum usuário cadastrado além do admin.")

# Rodapé
if 'logado' in st.session_state and st.session_state['logado']:
    st.sidebar.markdown("---")
    st.sidebar.info(
        "**Sistema de Gerenciamento de POPs e Rotas**\n\n"
    )

# Executar aplicação
if __name__ == "__main__":
    main()
