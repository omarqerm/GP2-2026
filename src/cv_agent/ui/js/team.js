// The owners of CV Insight, shown on the home page and on the About us page.
import { icon } from './components.js';
import { each, esc } from './html.js';

const TEAM = [
  { name: 'Omar Dyab', email: 'oma20221104@std.psut.edu.jo' },
  { name: 'Omar Alqerm', email: 'oma20210894@std.psut.edu.jo' },
];

const initials = (name) => name.split(' ').map((word) => word[0]).join('');

export const teamCards = () => `<ul class="team">${each(
  TEAM,
  (p) => `<li class="person">
    <span class="person__avatar" aria-hidden="true">${esc(initials(p.name))}</span>
    <div class="person__info">
      <strong>${esc(p.name)}</strong>
      <span class="person__role">Owner, CV Insight</span>
      <a class="link person__email" href="mailto:${esc(p.email)}">${icon('mail')}<span>${esc(p.email)}</span></a>
    </div>
  </li>`,
)}</ul>`;
