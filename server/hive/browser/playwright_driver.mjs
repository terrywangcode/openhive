import process from 'node:process';

const modulePath = process.argv[2];
if (!modulePath) {
  console.log(JSON.stringify({ status: 'error', error: { kind: 'runtime', message: 'Missing Playwright module path.' } }));
  process.exit(1);
}

const { chromium } = await import(modulePath);
const browser = await chromium.launch({ headless: true });
const sessions = new Map();

console.log(JSON.stringify({ status: 'ready' }));

process.stdin.setEncoding('utf8');
let buffer = '';
process.stdin.on('data', (chunk) => {
  buffer += chunk;
  void drainBuffer();
});
process.stdin.on('end', async () => {
  await closeAllSessions();
  await browser.close();
});

async function drainBuffer() {
  while (true) {
    const newlineIndex = buffer.indexOf('\n');
    if (newlineIndex === -1) {
      return;
    }
    const line = buffer.slice(0, newlineIndex);
    buffer = buffer.slice(newlineIndex + 1);
    if (!line.trim()) {
      continue;
    }
    let request;
    try {
      request = JSON.parse(line);
    } catch (error) {
      writeError('runtime', `Invalid JSON request: ${String(error)}`);
      continue;
    }
    const { command, payload } = request;
    try {
      const result = await handleCommand(command, payload || {});
      process.stdout.write(`${JSON.stringify({ status: 'ok', payload: result })}\n`);
    } catch (error) {
      process.stdout.write(`${JSON.stringify({ status: 'error', error: normalizeError(error) })}\n`);
    }
  }
}

async function handleCommand(command, payload) {
  switch (command) {
    case 'open_session':
      return openSession(payload);
    case 'navigate':
      return navigate(payload);
    case 'wait_for':
      return waitFor(payload);
    case 'snapshot':
      return snapshot(payload);
    case 'interact':
      return interact(payload);
    case 'close_session':
      return closeSession(payload);
    default:
      throw { kind: 'runtime', message: `Unsupported command: ${String(command)}` };
  }
}

async function openSession(payload) {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto(payload.start_url, { waitUntil: 'load', timeout: 30000 });
  sessions.set(payload.session_id, {
    context,
    page,
    lastSnapshotId: null,
    elementMap: new Map(),
    snapshotCounter: 0,
  });
  return buildPagePayload(payload.session_id, page, { origin: new URL(page.url()).origin });
}

async function navigate(payload) {
  const session = requireSession(payload.session_id);
  await session.page.goto(payload.url, { waitUntil: 'load', timeout: 30000 });
  invalidateSnapshot(session);
  return buildPagePayload(payload.session_id, session.page, { navigation_status: 'completed' });
}

async function waitFor(payload) {
  const session = requireSession(payload.session_id);
  if (payload.condition === 'url_contains') {
    const expected = String(payload.value || '');
    await session.page.waitForFunction((needle) => window.location.href.includes(needle), expected, {
      timeout: payload.timeout_ms,
    });
  } else if (payload.condition === 'text_contains') {
    const expected = String(payload.value || '');
    await session.page.waitForFunction((needle) => document.body.innerText.includes(needle), expected, {
      timeout: payload.timeout_ms,
    });
  } else if (payload.condition === 'element_visible') {
    const selector = selectorForRef(session, String(payload.element_ref || ''));
    await session.page.locator(selector).first().waitFor({ state: 'visible', timeout: payload.timeout_ms });
  } else if (payload.condition === 'load') {
    await session.page.waitForLoadState('load', { timeout: payload.timeout_ms });
  } else {
    throw { kind: 'runtime', message: `Unsupported wait condition: ${String(payload.condition)}` };
  }
  return buildPagePayload(payload.session_id, session.page, { wait_status: 'completed' });
}

async function snapshot(payload) {
  const session = requireSession(payload.session_id);
  session.snapshotCounter += 1;
  const snapshotId = `snap-${session.snapshotCounter}`;
  const evaluated = await session.page.evaluate(
    ({ snapshotId, maxElements, maxTextChars }) => {
      const interactive = Array.from(document.querySelectorAll('a, button, input, select, textarea'));
      const elements = interactive.slice(0, maxElements).map((element, index) => {
        const explicitRef = element.getAttribute('data-oh-ref') || `${element.tagName.toLowerCase()}-${index + 1}`;
        return {
          baseRef: explicitRef,
          selector: buildCssSelector(element),
          tag_name: element.tagName.toLowerCase(),
          role: element.getAttribute('role') || '',
          name:
            element.getAttribute('aria-label') ||
            element.getAttribute('name') ||
            element.getAttribute('placeholder') ||
            '',
          text: (element.innerText || element.textContent || '').trim(),
          enabled: !(element.disabled),
          value: 'value' in element ? String(element.value || '') : '',
          href: element instanceof HTMLAnchorElement ? element.href : null,
        };
      });
      return {
        current_url: window.location.href,
        page_title: document.title || '',
        visible_text: (document.body.innerText || '').slice(0, maxTextChars),
        elements,
      };

      function buildCssSelector(element) {
        if (element.id) {
          return `#${CSS.escape(element.id)}`;
        }
        const segments = [];
        let current = element;
        while (current && current.nodeType === Node.ELEMENT_NODE && current !== document.body) {
          const tagName = current.tagName.toLowerCase();
          let index = 1;
          let sibling = current.previousElementSibling;
          while (sibling) {
            if (sibling.tagName === current.tagName) {
              index += 1;
            }
            sibling = sibling.previousElementSibling;
          }
          segments.unshift(`${tagName}:nth-of-type(${index})`);
          current = current.parentElement;
        }
        segments.unshift('body');
        return segments.join(' > ');
      }
    },
    {
      snapshotId,
      maxElements: payload.max_elements,
      maxTextChars: payload.max_text_chars,
    }
  );
  session.lastSnapshotId = snapshotId;
  session.elementMap = new Map();
  const elements = evaluated.elements.map((element) => {
    const elementRef = `${snapshotId}:${element.baseRef}`;
    session.elementMap.set(elementRef, element.selector);
    return {
      element_ref: elementRef,
      tag_name: element.tag_name,
      role: element.role,
      name: element.name,
      text: element.text,
      enabled: Boolean(element.enabled),
      value: element.value,
      href: element.href,
    };
  });
  return {
    session_id: payload.session_id,
    current_url: evaluated.current_url,
    page_title: evaluated.page_title,
    snapshot: {
      snapshot_id: snapshotId,
      visible_text: evaluated.visible_text,
      elements,
    },
  };
}

async function interact(payload) {
  const session = requireSession(payload.session_id);
  const target = payload.element_ref || payload.selector;
  let selector;
  if (payload.element_ref) {
    selector = selectorForRef(session, payload.element_ref);
  } else if (payload.selector) {
    selector = payload.selector;
  } else {
    throw { kind: 'element_not_interactable', target: 'unknown', message: 'Missing browser interaction target.' };
  }
  const locator = session.page.locator(selector).first();
  if ((await locator.count()) === 0) {
    throw { kind: 'element_not_interactable', target, message: `Element not found for ${target}` };
  }

  if (payload.action === 'click') {
    await locator.click({ timeout: 30000 });
  } else if (payload.action === 'fill') {
    await locator.fill(String(payload.value || ''), { timeout: 30000 });
  } else if (payload.action === 'select') {
    await locator.selectOption(String(payload.value || ''), { timeout: 30000 });
  } else if (payload.action === 'press') {
    await locator.press(String(payload.value || ''), { timeout: 30000 });
  } else {
    throw { kind: 'runtime', message: `Unsupported interaction action: ${String(payload.action)}` };
  }
  await session.page.waitForTimeout(50);
  invalidateSnapshot(session);
  return buildPagePayload(payload.session_id, session.page, {
    interaction_status: 'completed',
    result_summary: `${String(payload.action)} completed`,
  });
}

async function closeSession(payload) {
  const session = requireSession(payload.session_id);
  await session.context.close();
  sessions.delete(payload.session_id);
  return {
    session_id: payload.session_id,
    closed: true,
  };
}

function selectorForRef(session, elementRef) {
  if (!session.lastSnapshotId || !elementRef.startsWith(`${session.lastSnapshotId}:`)) {
    throw { kind: 'element_ref_stale', target: elementRef, message: `Stale element ref: ${elementRef}` };
  }
  const selector = session.elementMap.get(elementRef);
  if (!selector) {
    throw { kind: 'element_ref_stale', target: elementRef, message: `Unknown element ref: ${elementRef}` };
  }
  return selector;
}

function requireSession(sessionId) {
  const session = sessions.get(sessionId);
  if (!session) {
    throw { kind: 'session_not_found', target: sessionId, message: `Session not found: ${sessionId}` };
  }
  return session;
}

function invalidateSnapshot(session) {
  session.lastSnapshotId = null;
  session.elementMap = new Map();
}

function buildPagePayload(sessionId, page, extra) {
  return {
    session_id: sessionId,
    current_url: page.url(),
    page_title: '',
    ...extra,
  };
}

function normalizeError(error) {
  if (error && typeof error === 'object' && 'kind' in error) {
    return {
      kind: String(error.kind),
      message: String(error.message || 'Playwright helper error.'),
      target: error.target ? String(error.target) : '',
    };
  }
  const text = String(error && error.message ? error.message : error);
  if (text.includes('Timeout')) {
    return { kind: 'timeout', message: text, target: '' };
  }
  return { kind: 'runtime', message: text, target: '' };
}

function writeError(kind, message) {
  process.stdout.write(`${JSON.stringify({ status: 'error', error: { kind, message, target: '' } })}\n`);
}

async function closeAllSessions() {
  for (const [sessionId, session] of sessions.entries()) {
    try {
      await session.context.close();
    } catch {
      // Ignore process shutdown cleanup errors.
    }
    sessions.delete(sessionId);
  }
}
