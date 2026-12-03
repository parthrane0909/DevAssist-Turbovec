<script setup lang="ts">
/**
 * AnimatedParticleBackground — subtle continuous motion of the EXISTING
 * background image. NO synthetic wave.
 *
 * Uses the exact supplied asset `/assets/particle-wave-background.webp`
 * (original `Pasted image.png` retained; NO replacement; NO new image; NO
 * modification of image content). NOT a generated particle grid, NOT a
 * sine-wave particle surface, NOT connecting lines, NOT Canvas, NOT extra
 * particle layers competing with the original, NO mouse distortion.
 *
 * A dedicated image layer is animated with **CSS `@keyframes backgroundFlow`
 * (transform translate3d + minimal scale, `alternate`, smooth easing, no
 * reset/jump/flicker, no stretch, no exposed edges, no horizontal overflow)**
 * creating a slow "living digital landscape" flow. No JS animation loop, no
 * new dependency, `pointer-events:none`, `aria-hidden`. `prefers-reduced-
 * motion` → static image. Performant (transform/opacity only; `will-change`;
 * `overflow:hidden`; responsive). Keeps original image; original retained.
 *
 * NOTE: previous Canvas-2D synthetic particle-wave version removed.
 */
const ASSET = '/assets/particle-wave-background.webp'
</script>

<template>
  <div
    class="animated-particle-background"
    aria-hidden="true"
  >
    <!-- original image; slow CSS flow; no synthetic wave; no distortion -->
    <div
      class="particle-background-image"
      :style="{ backgroundImage: `url(${ASSET})` }"
    />
    <!-- soft readability overlay + black cinematic; keeps original particle detail visible -->
    <div class="particle-overlay" />
  </div>
</template>

<style scoped>
.animated-particle-background {
  position: fixed;
  inset: 0;
  z-index: 0;
  overflow: hidden;            /* no exposed edges, no horizontal overflow */
  pointer-events: none;
  background: #050505;
}

.particle-background-image {
  position: absolute;
  inset: -3%;                  /* padding so translation/scaling never reveals edges */
  background-repeat: no-repeat;
  background-position: center;
  background-size: cover;      /* maintain aspect; no distortion/stretch */
  opacity: 0.55;               /* atmosphere, not foreground; not over-bright */
  transform-origin: center;
  will-change: transform;      /* animate transform only */
  animation: backgroundFlow 60s ease-in-out infinite alternate;
}

/* soft illumination + keep central readability; behind all content */
.particle-overlay {
  position: absolute;
  inset: 0;
  background:
    radial-gradient(70% 60% at 50% 42%, transparent 30%, rgba(5, 5, 5, 0.45) 100%),
    linear-gradient(180deg, rgba(5, 5, 5, 0.28), rgba(5, 5, 5, 0.12) 45%, rgba(5, 5, 5, 0.5));
  pointer-events: none;
}

/* gentle horizontal + subtle vertical + minimal scale; seamless; no jump/reset */
@keyframes backgroundFlow {
  0%   { transform: translate3d(-1%, 0, 0) scale(1.04); }
  50%  { transform: translate3d(0.5%, -0.6%, 0) scale(1.06); }
  100% { transform: translate3d(1%, 0.3%, 0) scale(1.04); }
}

@media (max-width: 640px) {
  .particle-background-image { background-position: 60% center; inset: -5%; }
}

@media (prefers-reduced-motion: reduce) {
  .particle-background-image { animation: none !important; transform: none !important; }
}
</style>
