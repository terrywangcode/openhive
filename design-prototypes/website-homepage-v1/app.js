const revealNodes = document.querySelectorAll('.reveal');

const revealObserver = new IntersectionObserver(
  (entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        entry.target.classList.add('is-visible');
        revealObserver.unobserve(entry.target);
      }
    });
  },
  {
    threshold: 0.12,
    rootMargin: '0px 0px -40px 0px',
  }
);

revealNodes.forEach((node) => revealObserver.observe(node));

const navLinks = document.querySelectorAll('.topnav a');
const sections = Array.from(navLinks)
  .map((link) => document.querySelector(link.getAttribute('href')))
  .filter(Boolean);

const sectionObserver = new IntersectionObserver(
  (entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) {
        return;
      }

      const id = `#${entry.target.id}`;
      navLinks.forEach((link) => {
        const active = link.getAttribute('href') === id;
        link.style.color = active ? 'var(--text)' : 'var(--text-dim)';
        link.style.background = active ? 'rgba(255, 255, 255, 0.04)' : 'transparent';
      });
    });
  },
  {
    threshold: 0.35,
    rootMargin: '-80px 0px -55% 0px',
  }
);

sections.forEach((section) => sectionObserver.observe(section));
