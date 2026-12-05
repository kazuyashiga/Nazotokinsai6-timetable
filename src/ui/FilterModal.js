import { Parser } from '../core/Parser.js';
import { closeTopLayer } from './motion.js';

/**
 * 「絞り込み・便利機能」モーダル（選択中のみ表示・完売非表示・折りたたみ既プレイ除外）
 * ※ 表示サイズ切替UIは設けない（標準サイズ一本化）
 */
export class FilterModal {
  constructor({ onFilterChange, onExcludeChange, isTitlePicked }) {
    this.onFilterChange = onFilterChange;
    this.onExcludeChange = onExcludeChange;
    this.isTitlePicked = isTitlePicked || (() => false);
    this.shows = [];
    this.showSelectedOnly = false;
    this.hideSoldOut = false;
    this.excludedTitles = new Set();

    this._bindEvents();
  }

  _bindEvents() {
    document.getElementById('filter-close-btn')?.addEventListener('click', () => this.close());
    document.getElementById('filter-apply-btn')?.addEventListener('click', () => this.close());
    document.getElementById('filter-reset-btn')?.addEventListener('click', () => this.reset());

    document.getElementById('filter-selected-only')?.addEventListener('change', (e) => {
      this.showSelectedOnly = Boolean(e.target.checked);
      this._emitFilterChange();
    });

    document.getElementById('filter-hide-sold-out')?.addEventListener('change', (e) => {
      this.hideSoldOut = Boolean(e.target.checked);
      this._emitFilterChange();
    });

    document.getElementById('exclude-played-list')?.addEventListener('change', (e) => {
      const cb = e.target.closest('input[type="checkbox"]');
      if (!cb) return;
      const title = cb.getAttribute('data-title');
      if (!title) return;
      if (cb.checked) this.excludedTitles.add(title);
      else this.excludedTitles.delete(title);
      this._updateActiveDot();
      if (this.onExcludeChange) this.onExcludeChange(this.excludedTitles);
    });
  }

  setContext(shows, savedExcludedTitles = []) {
    this.shows = shows || [];
    this.excludedTitles = new Set(savedExcludedTitles || []);
    this._updateActiveDot();
  }

  open() {
    this._renderExcludeList();
    const selectedOnly = document.getElementById('filter-selected-only');
    if (selectedOnly) selectedOnly.checked = this.showSelectedOnly;
    const hideSoldOut = document.getElementById('filter-hide-sold-out');
    if (hideSoldOut) hideSoldOut.checked = this.hideSoldOut;
    const dialog = document.getElementById('filter-dialog');
    if (dialog && typeof dialog.showModal === 'function') {
      dialog.showModal();
    }
  }

  close() {
    const dialog = document.getElementById('filter-dialog');
    if (dialog && dialog.open) {
      closeTopLayer(dialog);
    }
  }

  _renderExcludeList() {
    const list = document.getElementById('exclude-played-list');
    if (!list) return;

    const seen = new Set();
    const uniqueShows = [];
    this.shows.forEach(s => {
      if (s.title && !seen.has(s.title)) {
        seen.add(s.title);
        uniqueShows.push({ title: s.title, groupName: s.groupName || '不明' });
      }
    });

    list.innerHTML = uniqueShows.map(item => {
      const checked = this.excludedTitles.has(item.title) ? 'checked' : '';
      return `
        <label class="exclude-row">
          <input type="checkbox" data-title="${Parser.escapeHtml(item.title)}" ${checked}>
          <span>${Parser.escapeHtml(item.title)}（${Parser.escapeHtml(item.groupName)}）</span>
        </label>`;
    }).join('');
  }

  isTitleExcluded(title) {
    return this.excludedTitles.has(title);
  }

  /** 選択中のみ／完売非表示で絞り込んでいるか（参加済みの非表示は含めない） */
  hasMatchFilter() {
    return this.showSelectedOnly || this.hideSoldOut;
  }

  doesShowMatchFilter(show) {
    if (this.showSelectedOnly && !this.isTitlePicked(show && show.title)) return false;
    return true;
  }

  reset() {
    this.showSelectedOnly = false;
    this.hideSoldOut = false;
    this.excludedTitles.clear();
    const selectedOnly = document.getElementById('filter-selected-only');
    if (selectedOnly) selectedOnly.checked = false;
    const hideSoldOut = document.getElementById('filter-hide-sold-out');
    if (hideSoldOut) hideSoldOut.checked = false;
    this._renderExcludeList();
    this._updateActiveDot();
    if (this.onExcludeChange) this.onExcludeChange(this.excludedTitles);
    if (this.onFilterChange) this.onFilterChange();
  }

  _updateActiveDot() {
    const hasActive = this.excludedTitles.size > 0 || this.showSelectedOnly || this.hideSoldOut;
    document.getElementById('tools-open-btn')?.classList.toggle('has-active', hasActive);
  }

  _emitFilterChange() {
    this._updateActiveDot();
    if (this.onFilterChange) this.onFilterChange();
  }
}
