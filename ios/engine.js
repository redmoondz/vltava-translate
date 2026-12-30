// Isolate the Emscripten runtime and both models in one disposable instance.
async function createTranslator(bytes, parts) {
  function loadBergamot(Module) {
    var _malloc, _free, ___getTypeName;
    // @browsermt/bergamot-translator 0.4.9, MPL-2.0. See ios/README.md.
    /* BERGAMOT */
  }

  const lib = await new Promise((resolve, reject) => {
    const module = {
      print() {}, printErr() {}, onAbort: () => reject(new Error('engine')),
      onRuntimeInitialized: () => resolve(module),
      instantiateWasm(imports, ready) {
        const gemm = {};
        for (const name of ['prepare_a', 'prepare_b', 'prepare_b_from_transposed',
          'prepare_b_from_quantized_transposed', 'prepare_bias', 'multiply_and_add_bias',
          'select_columns_of_b']) {
          const method = 'int8_' + name;
          const symbol = method.replace(/_([a-z])/g, (_, c) => c.toUpperCase()) + 'Fallback';
          gemm[method] = (...args) => module.asm[symbol](...args);
        }
        imports.wasm_gemm = gemm;
        WebAssembly.instantiate(bytes.subarray(...parts.wasm), imports)
          .then(({instance}) => ready(instance)).catch(reject);
        return {};
      }
    };
    loadBergamot(module);
  });

  const service = new lib.BlockingService({cacheSize:0});
  const models = new Map();
  const config = [
    'beam-size: 1', 'normalize: 1.0', 'word-penalty: 0', 'cpu-threads: 0',
    'gemm-precision: int8shiftAlphaAll', 'skip-cost: true', 'alignment: soft',
    'quiet: true', 'quiet-translation: true', 'max-length-break: 96',
    'mini-batch-words: 256', 'workspace: 16', 'max-length-factor: 2.0'
  ].join('\n');

  async function load(pair) {
    if (models.has(pair)) return models.get(pair);
    async function read(key, alignment) {
      const gzip = bytes.subarray(...parts[pair + '.' + key]);
      const stream = new Blob([gzip]).stream().pipeThrough(new DecompressionStream('gzip'));
      const data = await new Response(stream).arrayBuffer();
      const memory = new lib.AlignedMemory(data.byteLength, alignment);
      memory.getByteArrayView().set(new Uint8Array(data));
      return memory;
    }
    const model = await read('model', 256);
    const shortlist = await read('lexicalShortlist', 64);
    const vocab = await read('vocab', 64);
    const vocabs = new lib.AlignedMemoryList();
    vocabs.push_back(vocab);
    const instance = new lib.TranslationModel(config, model, shortlist, vocabs, null);
    models.set(pair, instance);
    return instance;
  }

  return async function translate(target, texts) {
    const en = await load('cs-en');
    const ru = target === 'ru' && await load('en-ru');
    const input = new lib.VectorString();
    const options = new lib.VectorResponseOptions();
    let responses;
    try {
      for (const text of texts) {
        input.push_back(text);
        options.push_back({alignment:false, html:false, qualityScores:false});
      }
      responses = ru ? service.translateViaPivoting(en, ru, input, options)
        : service.translate(en, input, options);
      return texts.map((_, i) => {
        const response = responses.get(i);
        try { return response.getTranslatedText(); }
        finally { response.delete(); }
      });
    } finally {
      responses?.delete();
      input.delete();
      options.delete();
    }
  };
}

// A private worker keeps inference off the UI thread. No URL or network loader.
function workerMain() {
  let translate;
  self.onmessage = async ({data}) => {
    try {
      if (data.bytes) {
        translate = await createTranslator(data.bytes, data.parts);
        self.postMessage(true);
      } else {
        self.postMessage(await translate(data.target, data.texts));
      }
    } catch { self.postMessage(null); }
  };
}

// There is only one outstanding batch per page. A mode change aborts the old batch.
async function openEngine(bytes, parts, signal) {
  let worker;
  async function send(data) {
    let fail;
    const result = new Promise((resolve, reject) => {
      fail = () => reject(new Error('engine'));
      worker.onerror = e => { e.preventDefault(); fail(); };
      worker.onmessage = e => e.data ? resolve(e.data) : fail();
      signal.addEventListener('abort', fail, {once:true});
      worker.postMessage(data);
    });
    const timer = setTimeout(fail,60000);
    try { return await result; }
    finally {
      clearTimeout(timer);
      signal.removeEventListener('abort', fail);
      worker.onerror = worker.onmessage = null;
    }
  }
  try {
    const code = [createTranslator.toString(), '\n(', workerMain.toString(), ')();'];
    const url = URL.createObjectURL(new Blob(code, {type:'text/javascript'}));
    try {
      worker = new Worker(url);
      signal.addEventListener('abort', () => worker.terminate(), {once:true});
      await send({bytes, parts});
    } finally { URL.revokeObjectURL(url); }
    return (target, texts) => send({target, texts});
  } catch {
    worker?.terminate();
    if (signal.aborted) throw new Error('cancelled');
    // Some sites disallow blob workers. Use the same local runtime in the content world.
    const local = await createTranslator(bytes, parts);
    return async (target, texts) => {
      const results = [];
      for (let i=0; i<texts.length; i+=3) {
        // Yield between small groups so Safari can paint and handle cancellation.
        await new Promise(resolve => setTimeout(resolve, 0));
        if (signal.aborted) throw new Error('cancelled');
        results.push(...await local(target, texts.slice(i, i+3)));
      }
      return results;
    };
  }
}
