import React, { useState } from 'react'
import _ from 'lodash'
import moment from 'moment'
import 'moment/min/locales'
import Settings from './Settings.jsx'

const ORDERS = Array.from({ length: 4000 }, (_x, i) => ({
  id: i + 1,
  client: ['Alice', 'Bruno', 'Chloé', 'David', 'Emma'][i % 5] + ' ' + (i % 97),
  total: Math.round(Math.random() * 50000) / 100,
  date: moment().subtract(i, 'hours').toISOString(),
  status: ['payée', 'en attente', 'remboursée'][i % 3],
}))

function slowScore(o) { let s = 0; for (let k = 0; k < 2000; k++) s += (o.total * k) % 7; return s }

export default function App() {
  const [q, setQ] = useState('')
  const [tab, setTab] = useState('commandes')
  moment.locale('fr')
  const rows = _.sortBy(ORDERS.filter(o => o.client.toLowerCase().includes(q.toLowerCase())), o => -slowScore(o))
  const total = _.sumBy(rows, 'total')
  return (
    <div style={{ fontFamily: 'sans-serif', color: '#888' }}>
      <div style={{ display: 'flex', gap: 4 }}>
        <div onClick={() => setTab('commandes')} style={{ fontSize: 11, padding: 2 }}>Commandes</div>
        <div onClick={() => setTab('reglages')} style={{ fontSize: 11, padding: 2 }}>Réglages</div>
      </div>
      {tab === 'reglages' ? <Settings /> : (
        <>
          <h4>Commandes ({rows.length}) — total {total.toFixed(2)} €</h4>
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Chercher un client" />
          <table>
            <tbody>
              {rows.map(o => (
                <tr key={Math.random()}>
                  <td>{o.id}</td><td>{o.client}</td><td>{o.total} €</td>
                  <td>{moment(o.date).fromNow()}</td><td style={{ color: '#ccc' }}>{o.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  )
}
