import { describe, expect, it } from 'vitest';
import { tokenAfter, tokenField } from './followup.js';

describe('tokenAfter', () => {
  it('keeps the token of a completed answer', () => {
    expect(tokenAfter({ answer_token: 'a.b', llm_failed: false })).toBe('a.b');
  });
  it('drops the token of a failed answer', () => {
    expect(tokenAfter({ answer_token: 'a.b', llm_failed: true })).toBeNull();
  });
  it('is null when the server issued none', () => {
    expect(tokenAfter({ answer_token: null })).toBeNull();
    expect(tokenAfter({})).toBeNull();
    expect(tokenAfter(undefined)).toBeNull();
  });
});

describe('tokenField', () => {
  it('adds nothing without a token', () => {
    expect(tokenField(null)).toEqual({});
  });
  it('sends the token under the request field name', () => {
    expect(tokenField('a.b')).toEqual({ previous_answer_token: 'a.b' });
  });
});
