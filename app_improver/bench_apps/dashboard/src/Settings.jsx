import React from 'react'
import _ from 'lodash'
export default function Settings() {
  const options = _.range(1, 6).map(n => `Option ${n}`)
  return <div><h4>Réglages</h4>{options.map(o => <label key={o} style={{ display: 'block' }}><input type="checkbox" />{o}</label>)}</div>
}
