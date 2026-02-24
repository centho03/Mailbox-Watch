import HealthPanel from "./components/HealthPanel";
import StatusTable from "./components/StatusTable";
import AlertHistory from "./components/AlertHistory";
import ConfigEditor from "./components/ConfigEditor";
import { useStatusStream } from "./hooks/useStatusStream";

function App() {
  const groups = useStatusStream();

  return (
    <div className="min-h-screen bg-slate-100 font-sans text-gray-900 pb-12">
      <header className="bg-indigo-600 text-white shadow-md mb-8">
        <div className="max-w-7xl mx-auto px-4 py-6 sm:px-6 lg:px-8 flex items-center">
          <h1 className="text-2xl font-bold tracking-wider flex items-center space-x-3">
            <span className="text-3xl">🗂️</span>
            <span>Mailbox Watch</span>
          </h1>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-6">
        <HealthPanel groups={groups} />
        <StatusTable groups={groups} />

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch">
          <AlertHistory />
          <ConfigEditor />
        </div>
      </main>
    </div>
  );
}

export default App;
