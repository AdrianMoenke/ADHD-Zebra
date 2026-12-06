import { useMemo, useState } from 'react';
import { AnalysisFile, AnalysisMetrics } from '../../../../types';
import { useTutorial } from '../../../../contexts/TutorialContext';
import DevelopmentChartSection from './charts/DevelopmentChartSection';
import CapsuleChart from './charts/CapsuleChart';
import MainCriteriaCharts from './charts/MainCriteriaCharts';
import TopInsights from '../TopInsights';

interface StatisticsTabProps {
    files: AnalysisFile[];
    metrics: AnalysisMetrics | null;
}

type TabType = 'overview' | 'development' | 'categories';

export default function StatisticsTab({ files, metrics }: StatisticsTabProps) {
    const { setResultTab } = useTutorial();
    const [activeTab, setActiveTab] = useState<TabType>('overview');
    const [selectedYear, setSelectedYear] = useState<number | null>(null);

    const filteredFiles = useMemo(() => {
        if (selectedYear == null) return files;
        return files.filter(f => f.year === selectedYear);
    }, [files, selectedYear]);

    return (
        <div>
            {/* Header */}
            <div className="result-content-header">
                <h1>Statistiken</h1>
                <p>Entwicklungsverlauf und statistische Auswertung</p>
            </div>

            {/* Statistics Tabs */}
            <div className="statistics-tabs-container">
                <button
                    className={`statistics-tab-button ${activeTab === 'overview' ? 'active' : ''}`}
                    onClick={() => {
                        setActiveTab('overview');
                    }}
                >
                    Übersicht
                </button>
                <button
                    className={`statistics-tab-button ${activeTab === 'development' ? 'active' : ''}`}
                    onClick={() => {
                        setActiveTab('development');
                        setResultTab('statistics-development');
                    }}
                >
                    Entwicklungsverlauf
                </button>
                <button
                    className={`statistics-tab-button ${activeTab === 'categories' ? 'active' : ''}`}
                    onClick={() => {
                        setActiveTab('categories');
                        setResultTab('statistics-categories');
                    }}
                >
                    Kategorieverlauf
                </button>
            </div>

            {/* Tab Content */}
            <div id="statistics-tab" className="statistics-tab-content">
                {activeTab === 'overview' && (
                    <div className="statistics-split">
                        <div className="statistics-split-left">
                            <TopInsights files={filteredFiles} selectedYear={selectedYear} />
                        </div>
                        <div className="statistics-split-right">
                            <CapsuleChart
                                files={files}
                                metrics={metrics}
                                selectedYear={selectedYear}
                                onBarSelect={setSelectedYear}
                            />
                        </div>
                    </div>
                )}

                {activeTab === 'development' && (
                    <div className="statistics-section" style={{ padding: 0, border: 'none', background: 'transparent' }} >
                        <DevelopmentChartSection files={files} />
                    </div>
                )}

                {activeTab === 'categories' && (
                    <div className="statistics-section" style={{ padding: 0, border: 'none', background: 'transparent' }}>
                        <MainCriteriaCharts files={files} />
                    </div>
                )}
            </div>
        </div>
    );
}
