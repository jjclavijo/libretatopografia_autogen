from copy import deepcopy
from lxml import etree


STATION_TEMPLATE = etree.fromstring("""
<Records>
    <StationRecord>
        <StationName></StationName>
        <TheodoliteHeight></TheodoliteHeight>
        <RawTheodoliteHeight>
            <MeasurementMethod>TrueHeight</MeasurementMethod>
            <MeasuredHeight></MeasuredHeight>
            <HorizontalOffset>0.0000</HorizontalOffset>
            <VerticalOffset>0.0000</VerticalOffset>
        </RawTheodoliteHeight>
        <InstrumentID></InstrumentID>
        <AtmosphereID></AtmosphereID>
        <NumberOfBacksightMeasurements>1</NumberOfBacksightMeasurements>
        <NumberOfBacksightPoints>1</NumberOfBacksightPoints>
        <ScaleFactor>1.0</ScaleFactor>
        <ScaleType>Fixed</ScaleType>
        <ScaleFactorStandardError></ScaleFactorStandardError>
        <StationType>StandardResection</StationType>
    </StationRecord>

    <BackBearingRecord>
        <StationRecordID></StationRecordID>
        <Station></Station>
        <BackSight></BackSight>
        <Face1HorizontalCircle></Face1HorizontalCircle>
        <Face2HorizontalCircle></Face2HorizontalCircle>
        <OrientationCorrection></OrientationCorrection>
        <OrientationCorrectionStandardError></OrientationCorrectionStandardError>
    </BackBearingRecord>

    <TargetRecord>
        <PrismType></PrismType>
        <PrismConstant></PrismConstant>
        <TargetHeight></TargetHeight>
        <RawTargetHeight>
            <MeasurementMethod>TrueHeight</MeasurementMethod>
            <MeasuredHeight></MeasuredHeight>
            <HorizontalOffset>0.0000</HorizontalOffset>
            <VerticalOffset>0.0000</VerticalOffset>
        </RawTargetHeight>
    </TargetRecord>
</Records>
""")


def write_station(contexto):
    root = deepcopy(STATION_TEMPLATE)

    station = root.find('StationRecord')
    back = root.find('BackBearingRecord')
    target = root.find('TargetRecord')

    oc = contexto['station']['data']
    bk = contexto['back']['data']
    target_data = contexto['target_back']['data']

    station.find('StationName').text = oc['station_name']
    station.find('TheodoliteHeight').text = (
        f"{oc['theodolite_height']:.4f}"
    )
    station.find('RawTheodoliteHeight/MeasuredHeight').text = (
        f"{oc['theodolite_height']:.4f}"
    )

    back.find('Station').text = bk['station']
    back.find('BackSight').text = bk['backsight']
    back.find('Face1HorizontalCircle').text = (
        f"{bk['horizontal_circle']:.6f}"
    )

    target.find('PrismType').text = target_data['prism_type']
    target.find('PrismConstant').text = (
        f"{target_data['prism_constant']:.4f}"
    )
    target.find('TargetHeight').text = (
        f"{target_data['target_height']:.4f}"
    )
    target.find('RawTargetHeight/MeasuredHeight').text = (
        f"{target_data['target_height']:.4f}"
    )

    return root

POINT_TEMPLATE = etree.fromstring("""
<PointRecord>
    <Name></Name>
    <Code></Code>
    <Method></Method>
    <SurveyMethod>Fix</SurveyMethod>
    <Classification></Classification>
    <Deleted>false</Deleted>
    <Circle>
        <HorizontalCircle></HorizontalCircle>
        <VerticalCircle></VerticalCircle>
        <EDMDistance></EDMDistance>
        <Face>Face1</Face>
        <HorizontalCircleStandardError>0.001389</HorizontalCircleStandardError>
        <VerticalCircleStandardError>0.001389</VerticalCircleStandardError>
        <EDMDistanceStandardError></EDMDistanceStandardError>
    </Circle>
    <StationID></StationID>
    <BackBearingID></BackBearingID>
    <TargetID></TargetID>
</PointRecord>
""")

def write_point(data, station_id, backbearing_id, target_id):

    print(data)

    point = deepcopy(POINT_TEMPLATE)

    point.find('Name').text = data['name']
    point.find('Code').text = data['code']
    point.find('Method').text = data['method']
    point.find('Classification').text = data['classification']

    circle = point.find('Circle')
    circle.find('HorizontalCircle').text = (
        f"{data['horizontal_circle']:.6f}"
    )
    circle.find('VerticalCircle').text = (
        f"{data['vertical_circle']:.6f}"
    )

    if data['edm_distance'] is not None:
        circle.find('EDMDistance').text = (
            f"{data['edm_distance']:.11f}"
        )

        circle.find('EDMDistanceStandardError').text = (
            "0.00207969800"
        )

    point.find('StationID').text = station_id
    point.find('BackBearingID').text = backbearing_id
    point.find('TargetID').text = target_id

    return point

KEYED_POINT_TEMPLATE = etree.fromstring("""
<PointRecord>
    <Name></Name>
    <Code></Code>
    <Method>Coordinates</Method>
    <SurveyMethod>KeyedIn</SurveyMethod>
    <Classification>Normal</Classification>
    <Deleted>false</Deleted>
    <Grid>
        <North>5000.0000</North>
        <East>2000.0000</East>
        <Elevation>50.0000</Elevation>
    </Grid>
</PointRecord>
""")

def write_keyed_point(data):

    print(data)

    point = deepcopy(KEYED_POINT_TEMPLATE)

    point.find('Name').text = data['name']
    point.find('Code').text = data['code']
    #point.find('Method').text = data['method']
    #point.find('Classification').text = data['classification']

    grid = point.find('Grid')

    datagrid = data['grid']

    grid.find('North').text = f"{datagrid['north']:.4f}"
    grid.find('East').text = f"{datagrid['east']:.4f}"
    grid.find('Elevation').text = f"{datagrid['elevation']:.4f}"

    return point


TARGET_TEMPLATE = etree.fromstring("""
<TargetRecord>
    <PrismType></PrismType>
    <PrismConstant></PrismConstant>
    <TargetHeight></TargetHeight>
    <RawTargetHeight>
        <MeasurementMethod>TrueHeight</MeasurementMethod>
        <MeasuredHeight></MeasuredHeight>
        <HorizontalOffset>0.0000</HorizontalOffset>
        <VerticalOffset>0.0000</VerticalOffset>
    </RawTargetHeight>
</TargetRecord>
""")


def write_target(data):
    target = deepcopy(TARGET_TEMPLATE)

    target.find('PrismType').text = data['prism_type']
    target.find('PrismConstant').text = (
        f"{data['prism_constant']:.4f}"
    )
    target.find('TargetHeight').text = (
        f"{data['target_height']:.4f}"
    )
    target.find('RawTargetHeight/MeasuredHeight').text = (
        f"{data['target_height']:.4f}"
    )

    return target

