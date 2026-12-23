// SPDX-License-Identifier: 0BSD
import { describe, expect, it } from 'vitest';
import { nextMode, readMode } from '../src/lib/theme.js';

describe('theme', () => {
  it('cycles automatic, day, night', () => {
    expect(nextMode('auto')).toBe('day');
    expect(nextMode('day')).toBe('night');
    expect(nextMode('night')).toBe('auto');
  });
  it('reads the stored choice and defaults to automatic', () => {
    expect(readMode({ getItem: () => 'night' })).toBe('night');
    expect(readMode({ getItem: () => null })).toBe('auto');
    expect(readMode({ getItem: () => 'purple' })).toBe('auto');
  });
  it('stays automatic when storage is refused', () => {
    expect(readMode({ getItem: () => { throw new Error('denied'); } })).toBe('auto');
    expect(readMode(undefined)).toBe('auto');
  });
});
