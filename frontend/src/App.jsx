import { useEffect, useState } from 'react'
import Icone, { Cidade, Logo } from './Icones.jsx'

const API = import.meta.env.VITE_API_URL ?? ''

const BLOCOS = [
  { id: 'gastronomia', nome: 'Gastronomia', sub: 'restaurantes de vários estilos' },
  { id: 'barzinho', nome: 'Barzinho e violão', sub: 'música ao vivo' },
  { id: 'pesca', nome: 'Pesca', sub: 'rios e pesqueiros' },
  { id: 'cachoeiras', nome: 'Cachoeiras', sub: 'banho e trilhas' },
  { id: 'parques', nome: 'Parques e lagos', sub: 'caminhadas ao ar livre' },
  { id: 'historia', nome: 'História e fé', sub: 'igrejas e patrimônio' },
  { id: 'cultura', nome: 'Cultura e artes', sub: 'teatro, leitura e dança' },
  { id: 'cafes', nome: 'Cafés e doces', sub: 'pra uma pausa' },
  { id: 'compras', nome: 'Compras', sub: 'shopping e feiras' },
  { id: 'esporte', nome: 'Esporte', sub: 'clubes e quadras' },
  { id: 'familia', nome: 'Em família', sub: 'passeio com crianças' },
  { id: 'outro', nome: 'Outro', sub: 'escreva o que procura' },
]
const GRUPOS_GASTRONOMIA = [
  {
    titulo: 'Clássicos da cidade',
    itens: [
      ['caseira', 'Caseira / Goiana', '🍲'],
      ['churrasco', 'Churrasco', '🍖'],
      ['peixes', 'Peixes', '🐟'],
    ],
  },
  {
    titulo: 'Descontraído e noite',
    itens: [
      ['hamburguer', 'Hambúrguer', '🍔'],
      ['pizza', 'Pizza', '🍕'],
      ['pastelaria', 'Pastelaria', '🥟'],
    ],
  },
  {
    titulo: 'Culinária internacional',
    itens: [
      ['japonesa', 'Japonesa', '🍣'],
      ['mexicana', 'Mexicana', '🌮'],
      ['italiana', 'Italiana / Massas', '🍝'],
      ['portuguesa', 'Portuguesa', '🥘'],
      ['arabe', 'Árabe', '🥙'],
    ],
  },
]
const NOMES_GASTRO = Object.fromEntries(GRUPOS_GASTRONOMIA.flatMap((g) => g.itens.map(([id, nome]) => [id, nome])))
const DIAS = [['seg', 'Seg'], ['ter', 'Ter'], ['qua', 'Qua'], ['qui', 'Qui'], ['sex', 'Sex'], ['sab', 'Sáb'], ['dom', 'Dom']]
const PERIODOS = [
  { id: 'manha', nome: 'Manhã', faixa: 'a partir das 08h' },
  { id: 'tarde', nome: 'Tarde', faixa: '13h às 18h' },
  { id: 'noite', nome: 'Noite', faixa: 'a partir das 19h' },
]
const MODOS = [
  ['agentes', 'Automático: Gemini, com contingência offline'],
  ['gemini', 'Somente Gemini (online)'],
  ['local', 'Somente IA local: Llama (sem internet)'],
  ['offline', 'Somente plano B, sem IA'],
]
const ORIGEM = {
  gemini: 'Montado com IA (Gemini).',
  local: 'Montado com IA local (Llama), sem internet.',
  cache: 'Roteiro recuperado do cache, sem internet.',
  offline: 'Montado pelo plano B, sem IA.',
}
const CARREGANDO = [
  { titulo: 'Pesquisando os melhores lugares', detalhe: 'Filtrando atrativos que combinam com o seu perfil…' },
  { titulo: 'Calculando rotas e horários', detalhe: 'Conferindo distâncias a partir do Centro e o que abre no dia…' },
  { titulo: 'Organizando o ritmo do passeio', detalhe: 'Montando paradas confortáveis de ~2h sem correria…' },
  { titulo: 'Revisando o roteiro final', detalhe: 'Validando horários, refeições e dicas práticas…' },
]
const DICAS_ESPERA = [
  'Cada parada já traz a avaliação do Google e o link direto para a rota no Maps.',
  'O sistema confere automaticamente os dias e horários de funcionamento de cada local.',
  'Os tempos de trajeto mostram as opções de carro e a pé saindo do Centro.',
  'Se a internet cair, o sistema continua funcionando no modo offline.',
]
const hoje = DIAS[(new Date().getDay() + 6) % 7][0]

const lista = (itens) => (itens.length <= 1 ? itens.join('') : `${itens.slice(0, -1).join(', ')} e ${itens.at(-1)}`)

function Segmentado({ opcoes, valor, aoMudar, rotulo }) {
  return (
    <div className="seg" role="radiogroup" aria-label={rotulo}>
      {opcoes.map(([v, nome]) => (
        <button type="button" key={String(v)} role="radio" aria-checked={valor === v}
          className={valor === v ? 'on' : ''} onClick={() => aoMudar(v)}>{nome}</button>
      ))}
    </div>
  )
}

export default function App() {
  const [perfil, setPerfil] = useState({
    interesses: [], tipos_gastronomia: [], outro: '', dias: 1, dia_semana: hoje, periodos: ['manha', 'tarde'],
    observacoes: '', modo: 'agentes',
  })
  const [resposta, setResposta] = useState(null)
  const [carregando, setCarregando] = useState(false)
  const [passo, setPasso] = useState(0)
  const [segundos, setSegundos] = useState(0)
  const [erro, setErro] = useState('')
  const [opcoes, setOpcoes] = useState(false)
  const [modalGastro, setModalGastro] = useState(false)
  const [diaAberto, setDiaAberto] = useState(1)

  useEffect(() => {
    if (!modalGastro) return undefined
    const onKey = (e) => { if (e.key === 'Escape') setModalGastro(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [modalGastro])

  useEffect(() => {
    if (!carregando) { setSegundos(0); return undefined }
    const idPasso = setInterval(() => setPasso((p) => Math.min(p + 1, CARREGANDO.length - 1)), 4000)
    const idSeg = setInterval(() => setSegundos((s) => s + 1), 1000)
    return () => { clearInterval(idPasso); clearInterval(idSeg) }
  }, [carregando])

  const mudar = (campo, valor) => setPerfil((p) => ({ ...p, [campo]: valor }))
  const alternar = (campo, id) => setPerfil((p) => ({
    ...p, [campo]: p[campo].includes(id) ? p[campo].filter((x) => x !== id) : [...p[campo], id],
  }))
  const clicarBloco = (id) => {
    if (id === 'gastronomia') {
      const jaMarcado = perfil.interesses.includes('gastronomia')
      if (!jaMarcado) {
        alternar('interesses', 'gastronomia')
        setModalGastro(true)
      } else {
        alternar('interesses', 'gastronomia')
      }
      return
    }
    alternar('interesses', id)
  }
  const outroMarcado = perfil.interesses.includes('outro')
  const gastroMarcado = perfil.interesses.includes('gastronomia')

  async function gerarComPerfil(perfilAlvo) {
    if (perfilAlvo.periodos.length === 0) { setErro('Escolha pelo menos um período.'); return }
    const temOutro = perfilAlvo.interesses.includes('outro')
    const temGastro = perfilAlvo.interesses.includes('gastronomia')
    setErro(''); setResposta(null); setCarregando(true); setPasso(0)
    try {
      const corpo = {
        ...perfilAlvo,
        interesses: perfilAlvo.interesses.filter((i) => i !== 'outro'),
        tipos_gastronomia: temGastro ? perfilAlvo.tipos_gastronomia : [],
        outro: temOutro ? perfilAlvo.outro : '',
      }
      const r = await fetch(`${API}/api/roteiro`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) })
      if (!r.ok) throw new Error('O sistema não conseguiu montar o roteiro. Tente de novo.')
      setResposta(await r.json()); setDiaAberto(1); window.scrollTo(0, 0)
    } catch (err) {
      setErro(err.message.includes('fetch') ? 'O sistema não está respondendo. Confira se a janela do servidor está aberta.' : err.message)
    } finally {
      setCarregando(false)
    }
  }

  async function montar(e) {
    e.preventDefault()
    await gerarComPerfil(perfil)
  }

  function tentarPeriodo(novoPeriodo) {
    const atualizado = { ...perfil, periodos: [novoPeriodo] }
    setPerfil(atualizado)
    gerarComPerfil(atualizado)
  }

  function limparEscolhas() {
    setPerfil((p) => ({ ...p, interesses: [], tipos_gastronomia: [], outro: '', observacoes: '' }))
  }

  if (resposta) return <Resultado resposta={resposta} perfil={perfil} dia={diaAberto} setDia={setDiaAberto}
    voltar={() => setResposta(null)} aoTrocarPeriodo={tentarPeriodo} />

  return (
    <div className="tela">
      <aside className="painel">
        <div className="logo"><Logo />Descubra Rio Verde</div>
        <h1 className="chamada">Descubra<br />Rio Verde<span>do seu jeito.</span></h1>
        <p className="apoio">Conte o que você gosta e quanto tempo tem na cidade. Montamos um roteiro sob medida, com horários e trajeto entre as paradas.</p>
        <div className="cidade">
          <Cidade />
          <p>Igreja de São Sebastião, casarões históricos, Cristo Redentor, lavouras e as abóboras gigantes.</p>
        </div>
      </aside>

      <main className="conteudo formulario">
        <form onSubmit={montar}>
          <h2>Monte o seu roteiro</h2>
          <p className="ajuda">Escolha o que não pode faltar. Pode marcar vários.</p>
          <div className="grade" role="group" aria-label="Interesses">
            {BLOCOS.map((b) => {
              const on = perfil.interesses.includes(b.id)
              const subGastro = b.id === 'gastronomia' && on
                ? (perfil.tipos_gastronomia.length
                  ? `${perfil.tipos_gastronomia.slice(0, 2).map((t) => NOMES_GASTRO[t]).join(', ')}${perfil.tipos_gastronomia.length > 2 ? ` +${perfil.tipos_gastronomia.length - 2}` : ''}`
                  : 'qualquer estilo')
                : b.sub
              return (
                <button type="button" key={b.id} className={on ? 'bloco on' : 'bloco'} aria-pressed={on} onClick={() => clicarBloco(b.id)}>
                  <Icone nome={b.id} />
                  <span><strong>{b.nome}</strong><small>{subGastro}</small></span>
                </button>
              )
            })}
          </div>
          {gastroMarcado && (
            <div className="gastro-resumo">
              <span>
                <strong>Gastronomia:</strong>{' '}
                {perfil.tipos_gastronomia.length
                  ? lista(perfil.tipos_gastronomia.map((t) => NOMES_GASTRO[t]))
                  : 'qualquer estilo (variado)'}
              </span>
              <button type="button" className="gastro-editar" onClick={() => setModalGastro(true)}>
                Escolher estilos
              </button>
            </div>
          )}
          {outroMarcado && (
            <label className="outro">
              <span>Outro:</span>
              <input autoFocus value={perfil.outro} onChange={(e) => mudar('outro', e.target.value)} placeholder="ex.: lugar bonito pra ver o pôr do sol" />
            </label>
          )}

          <hr />
          <div className="duas">
            <div>
              <p className="rotulo"><b>Quantos dias?</b></p>
              <Segmentado rotulo="Quantos dias" opcoes={[[1, '1 dia'], [2, '2 dias'], [3, '3 dias']]} valor={perfil.dias} aoMudar={(v) => mudar('dias', v)} />
            </div>
            <div>
              <p className="rotulo"><b>Que dia você vai?</b><span>confere o que estará aberto</span></p>
              <Segmentado rotulo="Dia da semana" opcoes={DIAS} valor={perfil.dia_semana} aoMudar={(v) => mudar('dia_semana', v)} />
            </div>
          </div>

          <p className="rotulo rotulo-espaco"><b>Em quais períodos?</b><span>pode marcar mais de um</span></p>
          <div className="periodos" role="group" aria-label="Períodos">
            {PERIODOS.map((p) => {
              const on = perfil.periodos.includes(p.id)
              return (
                <button type="button" key={p.id} className={on ? 'per on' : 'per'} aria-pressed={on} onClick={() => alternar('periodos', p.id)}>
                  <Icone nome={p.id} /><span><strong>{p.nome}</strong><small>{p.faixa}</small></span>
                </button>
              )
            })}
          </div>

          <hr />
          <label className="rotulo" htmlFor="pedido"><b>Algum pedido especial?</b><span>opcional</span></label>
          <textarea id="pedido" rows="2" value={perfil.observacoes} onChange={(e) => mudar('observacoes', e.target.value)}
            placeholder="Ex.: vou com crianças, sou vegetariano, prefiro lugares com sombra…" />

          {erro && <p className="erro" role="alert">{erro}</p>}
          <div className="acao">
            <div className="acao-links">
              <button type="button" className="link-discreto" onClick={() => setOpcoes(!opcoes)}>Opções da apresentação</button>
              {(perfil.interesses.length > 0 || perfil.observacoes) && (
                <button type="button" className="link-discreto" onClick={limparEscolhas}>Limpar escolhas</button>
              )}
            </div>
            <button className="botao" disabled={carregando}>
              {carregando ? <><span className="girando" aria-hidden="true" />Montando roteiro…</> : 'Montar meu roteiro'}
            </button>
          </div>
          {opcoes && (
            <label className="opcoes">Qual IA usar
              <select value={perfil.modo} onChange={(e) => mudar('modo', e.target.value)}>
                {MODOS.map(([v, n]) => <option key={v} value={v}>{n}</option>)}
              </select>
            </label>
          )}
        </form>
      </main>

      {modalGastro && (
        <div className="modal-fundo" role="dialog" aria-modal="true" aria-label="Escolher tipos de comida"
          onClick={(e) => { if (e.target === e.currentTarget) setModalGastro(false) }}>
          <div className="modal-card">
            <div className="modal-cabecalho">
              <div>
                <h3>O que você tem vontade de comer?</h3>
                <p>Opcional — marque um ou vários estilos, ou deixe variado.</p>
              </div>
              <button type="button" className="modal-fechar" aria-label="Fechar" onClick={() => setModalGastro(false)}>✕</button>
            </div>
            <div className="modal-grupos">
              {GRUPOS_GASTRONOMIA.map((g) => (
                <div key={g.titulo} className="modal-grupo">
                  <span className="modal-grupo-titulo">{g.titulo}</span>
                  <div className="modal-grid">
                    {g.itens.map(([id, nome, emoji]) => {
                      const on = perfil.tipos_gastronomia.includes(id)
                      return (
                        <button type="button" key={id} className={on ? 'gastro-card on' : 'gastro-card'}
                          aria-pressed={on} onClick={() => alternar('tipos_gastronomia', id)}>
                          <span className="gastro-emoji" aria-hidden="true">{emoji}</span>
                          <span className="gastro-nome">{nome}</span>
                          <span className="gastro-check" aria-hidden="true">{on ? '✓' : ''}</span>
                        </button>
                      )
                    })}
                  </div>
                </div>
              ))}
            </div>
            <div className="modal-rodape">
              <button type="button" className="modal-sec"
                onClick={() => { mudar('tipos_gastronomia', []); setModalGastro(false) }}>
                Tanto faz (variado)
              </button>
              <button type="button" className="botao modal-ok" onClick={() => setModalGastro(false)}>
                Confirmar{perfil.tipos_gastronomia.length ? ` (${perfil.tipos_gastronomia.length})` : ''}
              </button>
            </div>
          </div>
        </div>
      )}

      {carregando && (
        <div className="modal-fundo" role="dialog" aria-modal="true" aria-label="Montando seu roteiro">
          <div className="modal-card modal-progresso" role="status" aria-live="polite">
            <div className="modal-prog-cabecalho">
              <div className="modal-prog-titulo">
                <span className="girando girando-grande" aria-hidden="true" />
                <div>
                  <h3>Montando seu roteiro…</h3>
                  <p>{CARREGANDO[passo].detalhe}</p>
                </div>
              </div>
              <span className="modal-tempo">{segundos}s</span>
            </div>
            <div className="progresso-barra">
              <div className="progresso-preenchimento" style={{ width: `${Math.min(94, 18 + passo * 24 + Math.min(segundos, 12) * 1.5)}%` }} />
            </div>
            <ol className="progresso-etapas">
              {CARREGANDO.map((et, idx) => {
                const estado = idx < passo ? 'feito' : idx === passo ? 'ativo' : 'pendente'
                return (
                  <li key={et.titulo} className={`etapa-item ${estado}`}>
                    <span className="etapa-ponto" aria-hidden="true">{estado === 'feito' ? '✓' : ''}</span>
                    <div>
                      <b>{et.titulo}</b>
                      {estado === 'ativo' && <small>{et.detalhe}</small>}
                    </div>
                  </li>
                )
              })}
            </ol>
            <p className="progresso-dica">💡 {DICAS_ESPERA[Math.floor(segundos / 5) % DICAS_ESPERA.length]}</p>
          </div>
        </div>
      )}
    </div>
  )
}

function pontoMapa(p) {
  const rural = p.categoria === 'cachoeiras' || /zona rural|rodovia|fazenda/i.test(`${p.bairro || ''} ${p.endereco || ''}`)
  if (rural && p.latitude != null && p.longitude != null) return `${p.latitude},${p.longitude}`
  const partes = [p.nome, p.bairro && !/zona rural/i.test(p.bairro) ? p.bairro : '', 'Rio Verde - GO'].filter(Boolean)
  return partes.join(', ')
}

function urlRotaParada(p) {
  return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(pontoMapa(p))}`
}

function urlRotaDia(paradas) {
  if (paradas.length === 0) return ''
  if (paradas.length === 1) return urlRotaParada(paradas[0])
  const origem = encodeURIComponent(pontoMapa(paradas[0]))
  const destino = encodeURIComponent(pontoMapa(paradas[paradas.length - 1]))
  const meio = paradas.slice(1, -1).map((p) => encodeURIComponent(pontoMapa(p))).join('|')
  return `https://www.google.com/maps/dir/?api=1&origin=${origem}&destination=${destino}${meio ? `&waypoints=${meio}` : ''}`
}

const ROTULO_PERIODO_BTN = { manha: 'Tentar pela Manhã', tarde: 'Tentar à Tarde', noite: 'Tentar à Noite' }

function Resultado({ resposta, perfil, dia, setDia, voltar, aoTrocarPeriodo }) {
  const [roteiro, setRoteiro] = useState(resposta.roteiro)
  const [modalLacuna, setModalLacuna] = useState(Boolean(resposta.roteiro?.sugestao_lacuna))
  useEffect(() => {
    setRoteiro(resposta.roteiro)
    setModalLacuna(Boolean(resposta.roteiro?.sugestao_lacuna))
  }, [resposta])
  const dias = [...new Set(roteiro.blocos.map((b) => b.dia))]
  const blocos = roteiro.blocos.filter((b) => b.dia === dia)
  const paradasDoDia = blocos.flatMap((b) => b.paradas)
  const primeiro = roteiro.blocos[0]
  const periodos = [...new Set(roteiro.blocos.map((b) => b.periodo_nome.toLowerCase()))]
  const quando = perfil.periodos.length === 3 ? 'dia inteiro' : lista(periodos)
  const [online, setOnline] = useState(() => (typeof navigator !== 'undefined' ? navigator.onLine : true))

  function adicionarAntesDaPrimeira(opcao) {
    const lac = roteiro.sugestao_lacuna
    if (!lac) return
    setRoteiro((prev) => {
      const novosBlocos = prev.blocos.map((b) => {
        if (b.dia !== lac.dia || b.periodo !== lac.periodo) return b
        const novaParada = { ...opcao, ordem: 1 }
        const restantes = b.paradas.map((p, idx) => ({
          ...p,
          ordem: idx + 2,
          deslocamento_texto: idx === 0 && p.deslocamento_texto?.startsWith('Saindo do Centro')
            ? p.deslocamento_texto.replace('Saindo do Centro', 'Trajeto até aqui')
            : p.deslocamento_texto,
        }))
        return { ...b, paradas: [novaParada, ...restantes] }
      })
      const todas = novosBlocos.flatMap((b) => b.paradas)
      return {
        ...prev,
        blocos: novosBlocos,
        total_paradas: todas.length,
        paradas_com_carro: todas.filter((p) => p.acesso === 'carro').length,
        sugestao_lacuna: null,
      }
    })
    setModalLacuna(false)
  }

  function trocarParada(diaAlvo, periodoAlvo, paradaId, alt) {
    setRoteiro((prev) => {
      const novosBlocos = prev.blocos.map((b) => {
        if (b.dia !== diaAlvo || b.periodo !== periodoAlvo) return b
        return {
          ...b,
          paradas: b.paradas.map((p) => {
            if (p.atrativo_id !== paradaId) return p
            const anteriorComoAlt = {
              atrativo_id: p.atrativo_id, nome: p.nome, categoria: p.categoria, categoria_nome: p.categoria_nome,
              descricao: p.descricao, endereco: p.endereco, bairro: p.bairro, refeicao: p.refeicao,
              acesso: p.acesso, acesso_texto: p.acesso_texto, motivo: p.motivo,
              nota_google: p.nota_google, total_avaliacoes: p.total_avaliacoes,
              latitude: p.latitude, longitude: p.longitude,
            }
            const novasAlts = [anteriorComoAlt, ...(p.alternativas || []).filter((x) => x.atrativo_id !== alt.atrativo_id)].slice(0, 2)
            return { ...p, ...alt, alternativas: novasAlts }
          }),
        }
      })
      const comCarro = novosBlocos.flatMap((b) => b.paradas).filter((p) => p.acesso === 'carro').length
      return { ...prev, blocos: novosBlocos, paradas_com_carro: comCarro }
    })
  }

  useEffect(() => {
    let ativo = true
    async function conferirConexao() {
      if (typeof navigator !== 'undefined' && !navigator.onLine) {
        if (ativo) setOnline(false)
        return
      }
      try {
        const r = await fetch(`${API}/api/conexao`)
        if (!r.ok) throw new Error('erro')
        const dados = await r.json()
        if (ativo) setOnline(Boolean(dados.online))
      } catch {
        if (ativo) setOnline(typeof navigator !== 'undefined' ? navigator.onLine : false)
      }
    }
    conferirConexao()
    const aoFicarOffline = () => setOnline(false)
    const aoFicarOnline = () => conferirConexao()
    window.addEventListener('offline', aoFicarOffline)
    window.addEventListener('online', aoFicarOnline)
    return () => {
      ativo = false
      window.removeEventListener('offline', aoFicarOffline)
      window.removeEventListener('online', aoFicarOnline)
    }
  }, [])

  return (
    <div className="tela">
      <aside className="painel">
        <div className="logo"><Logo />Descubra Rio Verde</div>
        <button className="voltar" onClick={voltar}><Icone nome="voltar" tamanho={18} />Voltar às escolhas</button>
        <h1 className="pronto">Seu roteiro está pronto.</h1>
        <dl className="resumo">
          <div><dt>Quando</dt><dd>{roteiro.blocos.length ? `${primeiro.dia_semana}${dias.length > 1 ? ` + ${dias.length - 1} dia${dias.length > 2 ? 's' : ''}` : ''}, ${quando}` : '—'}</dd></div>
          <div><dt>Paradas</dt><dd>{roteiro.total_paradas} {roteiro.total_paradas === 1 ? 'lugar' : 'lugares'}</dd></div>
          <div><dt>Transporte</dt><dd>{roteiro.paradas_com_carro === 0 ? 'Sem paradas que exigem carro'
            : `${roteiro.paradas_com_carro} ${roteiro.paradas_com_carro === 1 ? 'parada precisa' : 'paradas precisam'} de carro`}</dd></div>
        </dl>
        <div className="botoes">
          {paradasDoDia.length > 0 && (
            online ? (
              <a className="b2 b-rota-dia" href={urlRotaDia(paradasDoDia)} target="_blank" rel="noopener noreferrer">
                <Icone nome="externo" tamanho={16} />Rota completa do dia no Maps
              </a>
            ) : (
              <button type="button" className="b2 b-rota-dia offline" disabled title="Conecte-se à internet para abrir a rota no Google Maps">
                Sem conexão com a internet
              </button>
            )
          )}
          <button className="b2" onClick={voltar}>Montar outro roteiro</button>
        </div>
        <div className="cidade"><Cidade /></div>
      </aside>

      <main className="conteudo roteiro">
        <h2 className="titulo">{roteiro.titulo}</h2>
        <p className="sub">{roteiro.resumo}</p>

        {roteiro.alertas_topo?.length > 0 && (
          <div className="alerta-topo" role="alert">
            <Icone nome="alerta" tamanho={20} />
            <div className="alerta-corpo">
              {roteiro.alertas_topo.map((al, idx) => (
                <div key={idx} className="alerta-item">
                  <p>{al.mensagem}</p>
                  {al.periodos_sugeridos?.length > 0 && (
                    <div className="alerta-acoes">
                      {al.periodos_sugeridos.map((pid) => (
                        <button type="button" key={pid} className="btn-periodo-sug" onClick={() => aoTrocarPeriodo(pid)}>
                          {ROTULO_PERIODO_BTN[pid] || pid}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {dias.length > 1 && (
          <div className="seg abas" role="tablist">
            {dias.map((d) => {
              const nome = roteiro.blocos.find((b) => b.dia === d).dia_semana
              return <button key={d} role="tab" aria-selected={dia === d} className={dia === d ? 'on' : ''} onClick={() => setDia(d)}>Dia {d}, {nome.split('-')[0].toLowerCase()}</button>
            })}
          </div>
        )}

        {blocos.map((b) => (
          <section key={`${b.dia}-${b.periodo}`}>
            <div className="periodo"><Icone nome={b.periodo} /><b>{b.periodo_nome}</b><span>{b.faixa}</span></div>
            {b.paradas.length === 0 && <p className="vazio">Nenhum lugar aberto nesse período com as suas escolhas.</p>}
            {b.paradas.map((p) => (
              <div key={p.atrativo_id}>
                {p.deslocamento_texto && <div className="trajeto">{p.deslocamento_texto}</div>}
                <article className="parada">
                  <div className="hora"><b>{p.horario_chegada}</b><span>até {p.horario_saida}</span></div>
                  <div className="info">
                    <h3>{p.nome}</h3>
                    <div className="cat">{p.categoria_nome}{p.refeicao === 'almoco' ? ', com almoço' : p.refeicao === 'jantar' ? ', com jantar' : p.refeicao === 'almoco_e_jantar' ? ', com almoço e jantar' : ''}</div>
                    <p>{p.motivo && p.motivo.length > 25 ? p.motivo : p.descricao}</p>
                    <div className="meta">
                      {(p.bairro || p.endereco) && (
                        <span><Icone nome="local" tamanho={16} />{p.bairro || p.endereco}</span>
                      )}
                      {p.acesso === 'carro' && (
                        <span className="carro"><Icone nome="carro" tamanho={16} />{p.acesso_texto}</span>
                      )}
                      {p.nota_google != null && (
                        <span className="nota">
                          <Icone nome="estrela" tamanho={15} preenchido />
                          Avaliação no Google: {p.nota_google.toLocaleString('pt-BR')}
                          {p.total_avaliacoes ? ` (${p.total_avaliacoes.toLocaleString('pt-BR')} avaliações)` : ''}
                        </span>
                      )}
                    </div>
                    <div className="acoes-parada">
                      {online ? (
                        <a className="btn-rota" href={urlRotaParada(p)} target="_blank" rel="noopener noreferrer">
                          <Icone nome="externo" tamanho={14} />Ver rota no Maps
                        </a>
                      ) : (
                        <button type="button" className="btn-rota offline" disabled title="Conecte-se à internet para abrir a rota no Google Maps">
                          Sem conexão com a internet
                        </button>
                      )}
                    </div>
                    {p.alternativas?.length > 0 && (
                      <div className="alternativas">
                        <span className="alt-titulo">Outras opções para colocar no lugar:</span>
                        <div className="alt-lista">
                          {p.alternativas.map((alt) => (
                            <button type="button" key={alt.atrativo_id} className="alt-btn"
                              onClick={() => trocarParada(b.dia, b.periodo, p.atrativo_id, alt)}>
                              <span className="alt-info">
                                <b>{alt.nome}</b>
                                <small>
                                  {alt.nota_google != null ? `★ ${alt.nota_google.toLocaleString('pt-BR')}` : 'Sem nota'}
                                  {alt.total_avaliacoes ? ` (${alt.total_avaliacoes.toLocaleString('pt-BR')} aval.)` : ''}
                                  {alt.bairro ? ` · ${alt.bairro}` : ''}
                                </small>
                              </span>
                              <span className="alt-acao">Trocar</span>
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </article>
              </div>
            ))}
          </section>
        ))}

        {roteiro.avisos.length > 0 && (
          <div className="dica"><Icone nome="alerta" tamanho={20} />
            <ul>{roteiro.avisos.map((a, i) => <li key={i}>{a}</li>)}</ul>
          </div>
        )}

        <details className="como">
          <summary>Ver como o roteiro foi montado</summary>
          <p className="origem">{ORIGEM[resposta.modo] ?? ''}</p>
          <h4>Função de utilidade: por que cada lugar foi escolhido</h4>
          <p className="origem">Nota de 0 a 100: afinidade com o seu perfil (40%), avaliação no Google (40%) e proximidade (20%).</p>
          <table className="utilidade">
            <thead><tr><th>Lugar</th><th>Nota</th><th>Afinidade</th><th>Avaliação</th><th>Proximidade</th></tr></thead>
            <tbody>
              {roteiro.blocos.flatMap((b) => b.paradas).filter((p) => p.utilidade?.nota != null).map((p) => (
                <tr key={p.atrativo_id}><td>{p.nome}</td>
                  {['nota', 'afinidade', 'avaliacao', 'proximidade'].map((k) => <td key={k}>{Math.round(Math.max(p.utilidade[k], 0) * 100)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
          {roteiro.verificacoes.length > 0 && (<><h4>Verificações (Chain-of-Verification)</h4><ul>{roteiro.verificacoes.map((v, i) => <li key={i}>{v}</li>)}</ul></>)}
          {resposta.etapas.map((e, i) => <div key={i} className="etapa"><h4>{e.agente}</h4><pre>{e.saida}</pre></div>)}
        </details>
      </main>

      {modalLacuna && roteiro.sugestao_lacuna && (
        <div className="modal-fundo" role="dialog" aria-modal="true" aria-label="Sugestão para aproveitar o tempo livre">
          <div className="modal-card">
            <div className="modal-cabecalho">
              <div>
                <h3>Sua primeira parada abre só às {roteiro.sugestao_lacuna.primeira_parada_hora}!</h3>
                <p>
                  Você tem tempo livre desde as <b>{roteiro.sugestao_lacuna.inicio_livre}</b> antes da sua primeira parada. Quer encaixar uma atividade antes?
                </p>
              </div>
              <button type="button" className="modal-fechar" aria-label="Fechar" onClick={() => setModalLacuna(false)}>✕</button>
            </div>
            <div className="lacuna-opcoes">
              {roteiro.sugestao_lacuna.opcoes.map((op) => (
                <button type="button" key={op.atrativo_id} className="lacuna-btn" onClick={() => adicionarAntesDaPrimeira(op)}>
                  <div className="lacuna-info">
                    <span className="lacuna-cat">{op.categoria_nome} · {op.horario_chegada}–{op.horario_saida}</span>
                    <b>{op.nome}</b>
                    <small>
                      {op.nota_google != null ? `★ ${op.nota_google.toLocaleString('pt-BR')}` : ''}
                      {op.total_avaliacoes ? ` (${op.total_avaliacoes.toLocaleString('pt-BR')} aval.)` : ''}
                      {op.bairro ? ` · ${op.bairro}` : ''}
                    </small>
                  </div>
                  <span className="alt-acao">Adicionar</span>
                </button>
              ))}
            </div>
            <div className="modal-rodape">
              <button type="button" className="modal-sec" onClick={() => setModalLacuna(false)}>
                Não, começar direto às {roteiro.sugestao_lacuna.primeira_parada_hora}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
