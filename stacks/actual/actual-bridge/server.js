const express = require("express");
const api = require("@actual-app/api");

const app = express();
const PORT = process.env.PORT || 8008;

const SERVER_URL = process.env.ACTUAL_SERVER_URL || "http://actual-server:5006";
const PASSWORD = process.env.ACTUAL_PASSWORD;
const SYNC_ID = process.env.ACTUAL_SYNC_ID;

let ready = false;

// Simple queue so we never run two api calls concurrently
// (the underlying budget file access isn't safe for parallel writes/reads)
let queue = Promise.resolve();
function enqueue(fn) {
  const result = queue.then(fn);
  queue = result.catch(() => {}); // don't let one failure block the queue
  return result;
}

async function init() {
  await api.init({
    dataDir: "/data",
    serverURL: SERVER_URL,
    password: PASSWORD,
  });
  await api.downloadBudget(SYNC_ID);
  ready = true;
  console.log("Actual budget downloaded and ready");
}

app.use(express.json());

app.get("/health", (req, res) => res.json({ ready }));

app.get("/accounts", async (req, res) => {
  try {
    const accounts = await enqueue(() => api.getAccounts());
    const balances = await enqueue(() => Promise.all(
      accounts.map(async (a) => ({
        ...a,
        balance: await api.getAccountBalance(a.id),
      }))
    ));
    res.json(balances);
  } catch (e) {
    res.status(500).json({ error: e.message });
  }
});

app.get("/transactions", async (req, res) => {
  try {
    const { account, days = 30, start, end } = req.query;
    const endDate = end || new Date().toISOString().slice(0, 10);
    const startDate = start || new Date(Date.now() - days * 86400000).toISOString().slice(0, 10);

    let accountId = null;
    if (account) {
      const accounts = await enqueue(() => api.getAccounts());
      const match = accounts.find(
        (a) => a.name.toLowerCase() === String(account).toLowerCase()
      );
      if (!match) return res.status(404).json({ error: `No account named "${account}"` });
      accountId = match.id;
    }

    const txns = await enqueue(() =>
      accountId
        ? api.getTransactions(accountId, startDate, endDate)
        : api.runQuery(
            api.q("transactions")
              .filter({ date: { $gte: startDate, $lte: endDate } })
              .select("*")
          ).then((r) => r.data)
    );

    res.json(txns);
  } catch (e) {
    res.status(500).json({ error: e.message });
  }
});

app.get("/budget-summary", async (req, res) => {
  try {
    const month = req.query.month || new Date().toISOString().slice(0, 7);
    const categories = await enqueue(() => api.getCategories());
    const groups = await enqueue(() => api.getCategoryGroups());

    const summary = await enqueue(() =>
      Promise.all(
        categories.map(async (c) => ({
          category: c.name,
          group: groups.find((g) => g.id === c.group_id)?.name || null,
          budgeted: await api.getBudgetMonth(month).then(
            (m) => m.categoryGroups
              .flatMap((g) => g.categories)
              .find((cat) => cat.id === c.id)?.budgeted || 0
          ),
        }))
      )
    );

    res.json({ month, categories: summary });
  } catch (e) {
    res.status(500).json({ error: e.message });
  }
});

init()
  .then(() => app.listen(PORT, () => console.log(`Bridge listening on ${PORT}`)))
  .catch((e) => {
    console.error("Failed to init Actual API:", e);
    process.exit(1);
  });