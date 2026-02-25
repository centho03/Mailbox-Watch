import HealthPanel from "./components/HealthPanel";
import StatusTable from "./components/StatusTable";
import AlertHistory from "./components/AlertHistory";
import ConfigEditor from "./components/ConfigEditor";
import { useStatusStream } from "./hooks/useStatusStream";

function App() {
  const groups = useStatusStream();

  return (
    <div className="min-h-screen font-sans text-gray-900 pb-12 relative overflow-hidden">
      <header className="sticky top-0 z-50 bg-white/30 backdrop-blur-lg border-b border-white/40 shadow-sm mb-8">
        <div className="max-w-7xl mx-auto px-4 py-4 sm:px-6 lg:px-8 flex items-center">
          <h1 className="text-2xl font-bold tracking-wider flex items-center space-x-3 text-gray-800">
            <span className="text-3xl drop-shadow-sm">🗂️</span>
            <span className="bg-clip-text text-transparent bg-gradient-to-r from-gray-800 to-gray-600">Mailbox Watch</span>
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
