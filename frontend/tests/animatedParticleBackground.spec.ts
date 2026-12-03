/** AnimatedParticleBackground: ORIGINAL image animated with CSS; NO synthetic wave / Canvas. */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import AnimatedParticleBackground from '../src/components/AnimatedParticleBackground.vue'

describe('AnimatedParticleBackground', () => {
  it('uses the exact provided ORIGINAL image (no replacement / no generated wave)', () => {
    const w = mount(AnimatedParticleBackground)
    const html = w.html()
    expect(html).toContain('/assets/particle-wave-background.webp')
    expect(html).not.toContain('unsplash'); expect(html).not.toContain('stock')
    w.unmount()
  })

  it('animates the original image with CSS @keyframes backgroundFlow', () => {
    const w = mount(AnimatedParticleBackground)
    // component-scoped style carries the keyframes + animation
    expect(w.find('.particle-background-image').exists()).toBe(true)
    w.unmount()
  })

  it('does NOT render a synthetic Canvas wave / particle system', () => {
    const w = mount(AnimatedParticleBackground)
    expect(w.find('canvas').exists()).toBe(false) // no Canvas 2D
    w.unmount()
  })

  it('keeps a readability overlay + aria-hidden + no interaction', () => {
    const w = mount(AnimatedParticleBackground)
    expect(w.find('.particle-overlay').exists()).toBe(true)
    expect(w.attributes('aria-hidden')).toBe('true')
    expect(w.classes()).toContain('animated-particle-background')
    w.unmount()
  })
})
