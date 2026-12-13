# job-digest

Resumo semanal de ofertas de emprego para Coimbra ou 100% remotas, filtradas por perfil e palavras-chave.

```bash
pip install -r requirements.txt
python3 job_digest.py --days 7                           # perfil IT (Coimbra ≤ 20 km ou remoto)
python3 job_digest.py --profile geral --days 7           # perfil Natureza/Cultura/Secretariado/Desporto (Coimbra ≤ 50 km ou remoto)
python3 job_digest.py --profile geral --exclude prev.txt # exclui ofertas/URLs já enviados
```

- `job_digest.py`: itjobs.pt, net-empregos.com, perfis (`it` e `geral`), filtros (palavras-chave, distância, remoto), deduplicação (`--exclude`) e geração do resumo.
- `sources.py`: LinkedIn, landing.jobs, SAPO Emprego (Chrome via CDP em `localhost:29229`), Alerta Emprego, Expresso Emprego, Carga de Trabalhos,
  TecnoJobs, Teamlyzer, Bolsa da Ordem dos Engenheiros, NetEmprego, IEFP, BEP, Portal Emprego, Foundever, UC Apply, Indeed (Chrome/CDP) e Levels.fyi (MCP `mcp.levels.fyi`).

O envio é feito pelas automações semanais do Devin (Gmail).
