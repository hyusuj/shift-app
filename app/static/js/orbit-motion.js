(() => {
  const orbit = document.querySelector('.word-orbit__body');
  if (!orbit) return;

  const startKey = 'shift-orbit-started-at';
  const storage = window.sessionStorage;

  const getOrCreate = (key, createValue) => {
    try {
      const stored = storage.getItem(key);
      if (stored !== null) return stored;
      const value = String(createValue());
      storage.setItem(key, value);
      return value;
    } catch {
      return String(createValue());
    }
  };

  const seed = Number(getOrCreate('shift-orbit-seed', () => {
    const value = new Uint32Array(1);
    if (window.crypto?.getRandomValues) window.crypto.getRandomValues(value);
    else value[0] = Math.floor(Math.random() * 0x100000000);
    return value[0];
  })) >>> 0;
  const startedAt = Number(getOrCreate(startKey, Date.now));

  // A seeded hash makes the motion unpredictable to the eye while keeping
  // the same phase when the user moves between SHIFT pages in one tab.
  const randomAt = (segment, axis) => {
    let value = (seed ^ Math.imul(segment + 1, 0x9e3779b1) ^ Math.imul(axis + 3, 0x85ebca77)) >>> 0;
    value = Math.imul(value ^ (value >>> 16), 0x7feb352d);
    value = Math.imul(value ^ (value >>> 15), 0x846ca68b);
    value = (value ^ (value >>> 16)) >>> 0;
    return value / 0x100000000;
  };

  const segmentDuration = (segment) => 2300 + randomAt(segment, 3) * 1900;
  const angularVelocity = (segment, axis) => (randomAt(segment, axis) * 2 - 1) * 26;

  let segment = 0;
  let segmentStart = 0;
  const angles = [0, 0, 0];
  let elapsed = Math.max(0, Date.now() - startedAt);

  // Rebuild the current phase once after a page change; each animation frame
  // then advances only from the current segment instead of replaying history.
  while (segmentStart + segmentDuration(segment) <= elapsed) {
    const duration = segmentDuration(segment) / 1000;
    for (let axis = 0; axis < 3; axis += 1) {
      const startVelocity = angularVelocity(segment, axis);
      const endVelocity = angularVelocity(segment + 1, axis);
      angles[axis] += ((startVelocity + endVelocity) / 2) * duration;
    }
    segmentStart += segmentDuration(segment);
    segment += 1;
  }

  const updateOrbit = () => {
    elapsed = Math.max(0, Date.now() - startedAt);
    while (segmentStart + segmentDuration(segment) <= elapsed) {
      const duration = segmentDuration(segment) / 1000;
      for (let axis = 0; axis < 3; axis += 1) {
        const startVelocity = angularVelocity(segment, axis);
        const endVelocity = angularVelocity(segment + 1, axis);
        angles[axis] += ((startVelocity + endVelocity) / 2) * duration;
      }
      segmentStart += segmentDuration(segment);
      segment += 1;
    }

    const duration = segmentDuration(segment) / 1000;
    const progress = (elapsed - segmentStart) / 1000;
    const currentAngles = angles.map((angle, axis) => {
      const startVelocity = angularVelocity(segment, axis);
      const endVelocity = angularVelocity(segment + 1, axis);
      return angle + startVelocity * progress
        + ((endVelocity - startVelocity) * progress * progress) / (2 * duration);
    });

    orbit.style.transform = `rotateX(${(66 + currentAngles[0]).toFixed(2)}deg) rotateY(${(-18 + currentAngles[1]).toFixed(2)}deg) rotateZ(${currentAngles[2].toFixed(2)}deg)`;
    window.requestAnimationFrame(updateOrbit);
  };

  updateOrbit();
})();
